"""⏰ Time-window glow (2026-11-24) — two descriptive clock windows for the 🚩 Gajjala page, served for a reminder line.

Ajay 2026-11-24, verbatim: "We did some research yesterday about highest price action time 33% was after hours can you
add a reminder of that somwhere for me like radiating when we enter those timings".

The study (eod-audits/research/2026-11-22_winner_time_of_day/: report.md, prereg.md, tod.py) found the 33% is the FIRST
HOUR's share of winners' biggest burst; after hours holds about its fair share of the day's highs. Its results ship in
data/winner_time_of_day_2026_11_22.json (the study's results.json + additive per-sample keys, re-run by
backend/scripts/winner_time_of_day_2026_11_22.py — every original key byte-equal to the study's). This module reads that
file ONCE and builds every number in its sentences from it (or from a house constant by name) — none is typed here.

  W1 "⏰ Burst window" = the study's first-hour bucket (its label carries the clock: 09:30–10:30 ET).
  W2 "⏰ Second wave"  = the hours W2_HOURS of the file's hourly tables (15:00 + 16:00 → 15:00–17:00 ET).

Closed day (market_hours.gate.closed_reason) → `closed: true` (windows still listed; the FE never glows). Half day
(supply_demand.timeframes.HALF_DAYS): a window ending after that day's regular close is DROPPED, never shortened — the
study measured full sessions, and on a 13:00 close 15:00–17:00 is no longer "the close into after hours"; the served
`note` says so. A missing / corrupt file → `state: "fault"`, no windows, never a raise.

Display only: no gate, no push, no record, no trade. Descriptive timing, not an entry rule. UNMEASURED as a trade signal.

2026-12-09 — additive keys for the ⏰ clock strip (Ajay: "we have done some ideal time for trading can you add that some
where on the page to show clock and may be like an indicator or tag to show our ideal time and percentage of winenrs").
Every span serves its share of the burst starts beside its share of the clock and the multiple (`shares()` / `_span()`,
the study script's own null formula); W1 serves the part after GG's no-trade span (`rest`); the payload serves ISO
instants, GG's no-trade span (`quiet`), the next open session (`next`), a closed / half-day marker, the not-independent
caveat and the costs line. The ten legacy keys are built first, exactly as before; every additive key goes through
`_safe` (an exception → None + a log line), so an additive key can never turn a working payload into a fault.

2026-12-13 — plain share words (Ajay, verbatim: "I need to know which winder we are in.. I don't understand 33% vs 9.5").
The row no longer sets a share beside its clock share: every span reads "<pct>% of winners start their biggest move
<start>–<end> — <multiple>× the average pace" (SHORT_TPL, ending with PACE_TPL), from the SAME served `pct` and
`multiple` (the multiple is the served one, from the unrounded counts — never the two printed percentages divided).
"The average pace" = an even spread of the burst starts over the WHOLE tracked clock (the window itself and after
hours included), not a typical hour. The clock share moves to the fold, in one base line (BASE_TPL). `_clock_pct()` is
the ONE clock-share formula: `_span` calls it, and W1's fold sentence computes its base share from the clock it prints
(never the file's stored null share). `words` gains "NOW:" and "no window" (the FE types no served word). Wording only:
no number, no rule, no gate changed; no payload key added or removed.
"""
from __future__ import annotations

import functools
import json
import logging
import re
from datetime import date, datetime, time as dtime, timedelta
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

from chart_maps.gajjala import constants as GC

log = logging.getLogger("chart_maps.gajjala.time_windows")

ET = ZoneInfo("America/New_York")
KIND = "gajjala_time_windows"
API_PATH = "/chart-maps/gajjala/time-windows"
DATA_PATH = Path(__file__).resolve().parent / "data" / "winner_time_of_day_2026_11_22.json"
SAMPLE = "B_w40_universe"                 # the study's main sample (report.md "Main sample = B") — a key into the file
W1_BUCKET = "first hour 09:30-10:30"      # a key into the file's burst / peak tables; its label carries the clock
AH_BUCKET = "after hours 16:00-20:00"     # a key into the file's peak table (the after-hours fair-share line)
W2_HOURS = ("15:00", "16:00")             # keys into the file's hourly tables — W2 = these whole hours
SLOT_MIN = 15                             # the width of the file's *_quarter_k slots (the script's quarter_k)
W1_KEY, W2_KEY = "burst_window", "second_wave"
W1_LABEL, W2_LABEL = "⏰ Burst window", "⏰ Second wave"
TAIL = "Descriptive timing, not an entry rule. UNMEASURED as a trade signal. Not advice."
FAULT_TEXT = "⏰ time windows unavailable — the study file could not be read."
_CLOCK_RE = re.compile(r"(\d{2}:\d{2})-(\d{2}:\d{2})")
_STUDY_DATE_RE = re.compile(r"(\d{4})_(\d{2})_(\d{2})$")

# ── 2026-12-09 additive wording, plain words 2026-12-13 (no study number, no digit of the study) ────────────────────
QUIET_KEY = "no_trade_open"
QUIET_LABEL = "⏳ GG no-trade"
PACE_TPL = "%s× the average pace"                                # (multiple) — against an even spread over the clock
QUIET_UNTIL_TPL = "%s until %s"                                 # (QUIET_LABEL, first_end) — the NEXT-to-W1 piece
SHORT_TPL = "%s%% of winners start their biggest move %s–%s — %s× the average pace"   # (pct, start, end, multiple)
REST_SHORT_TPL = SHORT_TPL                                      # the rest span names its own range — no prefix
BASE_TPL = "%s–%s is %s%% of the %s–%s clock we track — the share an even spread would put there."   # fold only
CLOCK_TPL = "%s: " + SHORT_TPL + ". " + BASE_TPL                # the W2 fold line — (label, 4 row args, 5 base args)
REST_CLOCK_TPL = "After %s (%s–%s: %s%%, " + PACE_TPL + "): " + SHORT_TPL + ". " + BASE_TPL   # 14 args
CAVEAT_TPL = ("Same names repeat: %s days come from %s names, so the days are not independent and no share here "
              "has an error band adjusted for that (UNMEASURED).")
CAVEAT_MULT_TPL = " The nearer a multiple is to 1×, the less it says: %s."
WORDS = {"next": "next", "in": "in", "ends_in": "ends in", "now": "NOW:", "none": "no window"}
CLOSED_DAY_TPL = "closed today — %s"
HALF_DAY_TPL = "half day — closes %s ET"
COST_STUDY_REPORT = "eod-audits/research/2026-11-16_time_of_day/REPORT.md"
COST_TEXT = ("A busy clock is not a paying clock: the time-of-day study of our own trades (%s; provisional, in-sample) "
             "found no time of day that cleared its rule, and its 9/21 up-cross entries lost money after costs in every "
             "clock window — morning, midday, afternoon and after hours." % COST_STUDY_REPORT)
WINDOW_EXTRA = ("pct", "clock_pct", "multiple", "short_text", "clock_text", "start_at", "end_at", "quiet_text", "rest")


# ── the file, read once ──────────────────────────────────────────────────────────────────────────────────────────────
@functools.lru_cache(maxsize=4)
def _load(path: str) -> Optional[dict]:
    """The study file (one read per path per process); None when it is missing or not a JSON object."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception as exc:                                  # missing / unreadable / corrupt
        log.warning("time_windows: %s unreadable: %s", path, type(exc).__name__)
        return None
    return data if isinstance(data, dict) else None


def _hm(s: str) -> int:
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def _fmt(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _clock(label: str) -> tuple:
    """(start, end) minutes-of-day from a study bucket label ('… 09:30-10:30')."""
    m = _CLOCK_RE.search(label)
    if not m:
        raise ValueError(f"no clock in bucket label {label!r}")
    return _hm(m.group(1)), _hm(m.group(2))


def _row(table: list, bucket: str) -> dict:
    for r in table:
        if r.get("bucket") == bucket:
            return r
    raise KeyError(bucket)


def _pct(k: int, n: int) -> float:
    if not isinstance(n, int) or n <= 0:
        raise ValueError("empty sample")
    return round(100.0 * k / n, 1)


def _clock_pct(minutes: int, clock_min: int) -> float:
    """A span's share of the tracked clock (the study script's null formula) — the ONE place it is computed."""
    return round(100.0 * minutes / clock_min, 1)


def _slot_sum(quarter_k: dict, start: int, end: int) -> int:
    return sum(int(v) for k, v in quarter_k.items() if start <= _hm(k) < end)


def _study_date() -> str:
    m = _STUDY_DATE_RE.search(DATA_PATH.stem)
    return "-".join(m.groups()) if m else DATA_PATH.stem


def numbers(data: dict) -> dict:
    """Every number the sentences print, read from the study file (raises on a malformed file)."""
    s = data[SAMPLE]
    burst, peak = s["burst"], s["peak"]
    clocks = [_clock(r["bucket"]) for r in burst]
    clock_start, clock_end = min(a for a, _ in clocks), max(b for _, b in clocks)
    clock_min = sum(b - a for a, b in clocks)
    w1s, w1e = _clock(W1_BUCKET)
    b1 = _row(burst, W1_BUCKET)
    n_burst = int(b1["n"])
    open_min = _hm(_open_hhmm())
    first_n = int(GC.NO_TRADE_AFTER_OPEN_MIN)
    bq = s["burst_quarter_k"]
    first_pct = _pct(_slot_sum(bq, open_min, open_min + first_n), n_burst) if first_n % SLOT_MIN == 0 else None
    w2s, w2e = _hm(W2_HOURS[0]), _hm(W2_HOURS[-1]) + 60
    hourly = s["peak_hourly"]
    busiest = max(hourly, key=lambda h: hourly[h])
    ah = _row(peak, AH_BUCKET)
    ahs, ahe = _clock(AH_BUCKET)
    lo, hi = ah["ci"]
    return {
        "clock_start": _fmt(clock_start), "clock_end": _fmt(clock_end),
        "w1_start": _fmt(w1s), "w1_end": _fmt(w1e),
        "w1_burst_pct": b1["pct"],
        "w1_clock_pct": b1["null_pct"],
        "w1_multiple": round((b1["k"] / n_burst) / ((w1e - w1s) / clock_min), 1),
        "open": _fmt(open_min), "first_n": first_n,
        "first_end": _fmt(open_min + first_n), "first_pct": first_pct,
        "w2_start": _fmt(w2s), "w2_end": _fmt(w2e),
        "w2_burst_pct": _pct(_slot_sum(bq, w2s, w2e), n_burst),
        "busiest_hour": busiest, "busiest_end": _fmt(_hm(busiest) + 60), "busiest_pct": hourly[busiest],
        "busiest_in_w2": w2s <= _hm(busiest) < w2e,
        "ah_start": _fmt(ahs), "ah_end": _fmt(ahe), "ah_pct": ah["pct"], "ah_clock_pct": ah["null_pct"],
        "ah_lo": lo, "ah_hi": hi,
        "ah_share": "fair" if lo <= ah["null_pct"] <= hi else ("more" if lo > ah["null_pct"] else "less"),
        "burst_window_min": s["burst_window_min"],
        "n_days": s["n_days"], "symbols": s["symbols"], "first_day": s["first_day"], "last_day": s["last_day"],
        "float_max_shares": s["float_max_shares"], "min_high_gain_pct": s["min_high_gain_pct"],
        "clock_min": clock_min, "n_burst": n_burst,
    }


def _open_hhmm() -> str:
    """The regular open, from the house clock (daytrading.data.ET_RTH_OPEN) — never typed."""
    from daytrading.data import ET_RTH_OPEN
    return ET_RTH_OPEN.strftime("%H:%M")


# ── the served sentences ─────────────────────────────────────────────────────────────────────────────────────────────
def _w1_text(x: dict) -> str:
    """W1's fold sentence; its base share is COMPUTED from the clock it prints (never the file's stored null share)."""
    base = _clock_pct(_hm(x["w1_end"]) - _hm(x["w1_start"]), x["clock_min"])
    t = (("%s %s–%s ET: %s%% of the winners' biggest %d-minute burst started in this hour — " + PACE_TPL + ". "
          + BASE_TPL)
         % (W1_LABEL, x["w1_start"], x["w1_end"], x["w1_burst_pct"], x["burst_window_min"], x["w1_multiple"],
            x["w1_start"], x["w1_end"], base, x["clock_start"], x["clock_end"]))
    if x["first_pct"] is not None:
        t += (" %s%% started %s–%s, inside GG's first %d minutes — he takes no trades then."
              % (x["first_pct"], x["open"], x["first_end"], x["first_n"]))
    return t


def _ah_words(x: dict) -> str:
    share = {"fair": "about its fair share", "more": "more than its share", "less": "less than its share"}[x["ah_share"]]
    return ("After hours as a whole (%s–%s) holds %s%% of the day's highs on %s%% of the clock — %s."
            % (x["ah_start"], x["ah_end"], x["ah_pct"], x["ah_clock_pct"], share))


def _divergence_words() -> str:
    """The 🧨 Divergence study's after-hours read, from GC.DIVERGENCE_IS / _WINDOW (the high_si.honesty() source)."""
    from chart_maps.gajjala import divergence_tab as DVT
    is_from, is_to, n_sessions = GC.DIVERGENCE_IS_WINDOW
    ah = GC.DIVERGENCE_IS["ah"]
    return ("The 🧨 Divergence rule's after-hours entries %s in its study (%d trades, %s%% net per trade [%s, %s], "
            "%d sessions %s → %s)."
            % (ah["word"], ah["trades"], DVT._sgn(ah["mean_net"]), DVT._sgn(ah["lo"]), DVT._sgn(ah["hi"]),
               n_sessions, is_from, is_to))


def _w2_text(x: dict) -> str:
    t = "%s %s–%s ET: %s%% of the bursts started here (the close into after hours)" % (
        W2_LABEL, x["w2_start"], x["w2_end"], x["w2_burst_pct"])
    if x["busiest_in_w2"]:
        t += "; %s–%s is the busiest hour for the day's high (%s%%)" % (
            x["busiest_hour"], x["busiest_end"], x["busiest_pct"])
    return t + ". " + _ah_words(x) + " " + _divergence_words()


def _float_words(shares) -> str:
    if not isinstance(shares, (int, float)) or shares <= 0:
        return ""
    return ", float ≤ %gM shares" % (shares / 1e6)


def source_text(x: dict) -> str:
    gain = (" (%s–%s high ≥ +%d%% over the prior close)" % (x["clock_start"], x["clock_end"], x["min_high_gain_pct"])
            if isinstance(x.get("min_high_gain_pct"), int) else "")
    return ("Study %s, winner days%s: %s days / %s names%s, %s → %s. %s"
            % (_study_date(), gain, f"{x['n_days']:,}", f"{x['symbols']:,}", _float_words(x["float_max_shares"]),
               x["first_day"], x["last_day"], TAIL))


# ── the payload ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _closed_reason(now_et: datetime) -> Optional[str]:
    from market_hours import gate as MG
    return MG.closed_reason(now_et)


def _half_day_close(day: date) -> Optional[dtime]:
    """The regular close of a house-calendar half day; None on a full session."""
    from supply_demand.timeframes import HALF_DAYS
    if day.isoformat() not in HALF_DAYS:
        return None
    from catalysts.medical.reaction import rth_close_time
    return rth_close_time(day)


def _split_half(windows: list, day: date) -> tuple:
    """(kept, dropped, half_close_or_None) — a window ending after a half day's regular close is DROPPED, never cut."""
    half = _half_day_close(day)
    dropped = []
    if half is not None:
        dropped = [w for w in windows if _hm(w["end"]) > half.hour * 60 + half.minute]
        windows = [w for w in windows if w not in dropped]
    return windows, dropped, half


# ── 2026-12-09 additive keys (each one through _safe — never able to break the legacy keys) ─────────────────────────
def _safe(name: str, fn):
    """fn(); on ANY exception → a log line and None."""
    try:
        return fn()
    except Exception as exc:
        log.warning("time_windows: additive %s failed: %s", name, type(exc).__name__)
        return None


def _at(day: date, hhmm: str) -> str:
    """The ISO instant of an ET wall-clock time on `day` (the offset follows DST)."""
    return datetime.combine(day, dtime(*divmod(_hm(hhmm), 60)), tzinfo=ET).isoformat()


def _span(bq: dict, x: dict, start: str, end: str) -> dict:
    """A span's share of the burst starts, its share of the clock (the study script's null formula) and the multiple."""
    k = _slot_sum(bq, _hm(start), _hm(end))
    minutes = _hm(end) - _hm(start)
    return {"pct": _pct(k, x["n_burst"]),
            "clock_pct": _clock_pct(minutes, x["clock_min"]),
            "multiple": round((k / x["n_burst"]) / (minutes / x["clock_min"]), 1)}


def shares(data: dict, x: dict) -> dict:
    """{"w1", "w2", "first", "rest"} — first / rest only on the slot grid and when GG's span ends inside W1."""
    bq = data[SAMPLE]["burst_quarter_k"]
    out = {"w1": _span(bq, x, x["w1_start"], x["w1_end"]), "w2": _span(bq, x, x["w2_start"], x["w2_end"]),
           "first": None, "rest": None}
    if x["first_pct"] is not None and _hm(x["first_end"]) < _hm(x["w1_end"]):
        out["first"] = _span(bq, x, x["open"], x["first_end"])
        out["rest"] = _span(bq, x, x["first_end"], x["w1_end"])
    return out


def _window_extra(w: dict, x: dict, sh: Optional[dict], day: date) -> dict:
    """The WINDOW_EXTRA keys for one window (shares None → share fields None, instants still served)."""
    out = dict.fromkeys(WINDOW_EXTRA)
    out["start_at"], out["end_at"] = _at(day, w["start"]), _at(day, w["end"])
    span = sh.get({W1_KEY: "w1", W2_KEY: "w2"}[w["key"]]) if sh else None
    if span:
        out["pct"], out["clock_pct"], out["multiple"] = span["pct"], span["clock_pct"], span["multiple"]
        out["short_text"] = SHORT_TPL % (span["pct"], w["start"], w["end"], span["multiple"])
        if w["key"] == W2_KEY:
            out["clock_text"] = CLOCK_TPL % (W2_LABEL, span["pct"], w["start"], w["end"], span["multiple"],
                                             w["start"], w["end"], span["clock_pct"], x["clock_start"], x["clock_end"])
    if _hm(w["start"]) <= _hm(x["open"]) < _hm(w["end"]):
        out["quiet_text"] = QUIET_UNTIL_TPL % (QUIET_LABEL, x["first_end"])
    rest, first = (sh.get("rest"), sh.get("first")) if sh else (None, None)
    if w["key"] == W1_KEY and rest and first:
        out["rest"] = {
            "start": x["first_end"], "end": w["end"],
            "pct": rest["pct"], "clock_pct": rest["clock_pct"], "multiple": rest["multiple"],
            "short_text": REST_SHORT_TPL % (rest["pct"], x["first_end"], w["end"], rest["multiple"]),
            "clock_text": REST_CLOCK_TPL % (QUIET_LABEL, x["open"], x["first_end"], first["pct"], first["multiple"],
                                            rest["pct"], x["first_end"], w["end"], rest["multiple"],
                                            x["first_end"], w["end"], rest["clock_pct"], x["clock_start"],
                                            x["clock_end"]),
            "start_at": _at(day, x["first_end"]),
        }
    return out


def _quiet_for(x: dict, sh: Optional[dict], day: date) -> dict:
    """GG's no-trade span after the open; its share fields are None off the slot grid (the span is still served)."""
    f = sh.get("first") if sh else None
    return {"key": QUIET_KEY, "start": x["open"], "end": x["first_end"], "label": QUIET_LABEL,
            "pct": f["pct"] if f else None, "clock_pct": f["clock_pct"] if f else None,
            "multiple": f["multiple"] if f else None,
            "start_at": _at(day, x["open"]), "end_at": _at(day, x["first_end"])}


def _next_block(x: dict, sh: Optional[dict], base: list, day: date) -> Optional[dict]:
    """The next open session's windows (house calendar), decorated for THAT date; None if it is not a market day."""
    from catalysts.medical.reaction import is_market_day, next_market_day
    nd = next_market_day(day)
    if not is_market_day(nd):
        return None
    kept, _dropped, nhalf = _split_half([dict(w) for w in base], nd)
    windows = []
    for w in kept:
        w.update(_window_extra(w, x, sh, nd))
        windows.append(w)
    return {"date": nd.isoformat(), "half_day": nhalf is not None, "windows": windows, "quiet": _quiet_for(x, sh, nd)}


def _day_text(reason: Optional[str], half: Optional[dtime]) -> Optional[str]:
    if reason is not None:
        return CLOSED_DAY_TPL % reason
    if half is not None:
        return HALF_DAY_TPL % half.strftime("%H:%M")
    return None


def _caveat_text(x: dict, windows: list) -> str:
    """The multiples sentence is dropped when no kept window has a multiple (shares() failed), never left dangling."""
    mults = ", ".join("%s %s×" % (w["label"], w["multiple"]) for w in windows if w.get("multiple") is not None)
    return CAVEAT_TPL % (f"{x['n_days']:,}", f"{x['symbols']:,}") + (CAVEAT_MULT_TPL % mults if mults else "")


def _extras(data: dict, x: dict, day: date, reason, half, base: list, kept: list) -> dict:
    """Every additive key, each through _safe; decorates the kept windows in place. Never raises."""
    sh = _safe("shares", lambda: shares(data, x))
    for w in kept:
        w.update(_safe("window", lambda w=w: _window_extra(w, x, sh, day)) or dict.fromkeys(WINDOW_EXTRA))
    return {
        "quiet": _safe("quiet", lambda: _quiet_for(x, sh, day)),
        "next": _safe("next", lambda: _next_block(x, sh, base, day)),
        "day_text": _safe("day_text", lambda: _day_text(reason, half)),
        "caveat_text": _safe("caveat_text", lambda: _caveat_text(x, kept)),
        "cost_text": COST_TEXT,
        "words": dict(WORDS),
    }


def fault_payload(day: str, closed: bool, reason: Optional[str]) -> dict:
    return {"kind": KIND, "date": day, "closed": closed, "closed_reason": reason, "half_day": False,
            "state": "fault", "windows": [], "note": None, "source_text": None, "fault_text": FAULT_TEXT,
            "quiet": None, "next": None, "day_text": None, "caveat_text": None, "cost_text": None,
            "words": dict(WORDS)}


def build(now: Optional[datetime] = None, path: Optional[Path] = None) -> dict:
    """The served block for `now` (default: the wall clock) — never raises."""
    n = (now or datetime.now(ET))
    n = n.astimezone(ET) if n.tzinfo else n.replace(tzinfo=ET)
    day = n.date()
    try:
        reason = _closed_reason(n)
    except Exception as exc:                                  # the gate's holiday table unreadable → not closed
        log.warning("time_windows: closed_reason failed: %s", type(exc).__name__)
        reason = None
    closed = reason is not None
    data = _load(str(path or DATA_PATH))
    if data is None:
        return fault_payload(day.isoformat(), closed, reason)
    try:
        x = numbers(data)
        windows = [
            {"key": W1_KEY, "start": x["w1_start"], "end": x["w1_end"], "label": W1_LABEL, "text": _w1_text(x)},
            {"key": W2_KEY, "start": x["w2_start"], "end": x["w2_end"], "label": W2_LABEL, "text": _w2_text(x)},
        ]
        src = source_text(x)
    except Exception as exc:                                  # malformed file → the fault shape
        log.warning("time_windows: study file malformed: %s", type(exc).__name__)
        return fault_payload(day.isoformat(), closed, reason)
    note = None
    base = [dict(w) for w in windows]                         # the next session's copies: before the drop, undecorated
    windows, dropped, half = _split_half(windows, day)
    if dropped:
        note = ("Half day — the regular session closes %s ET, so %s (measured on full sessions) %s not shown today."
                % (half.strftime("%H:%M"), " and ".join("%s %s–%s" % (w["label"], w["start"], w["end"])
                                                        for w in dropped), "is" if len(dropped) == 1 else "are"))
        src = src + " " + note
    p = {"kind": KIND, "date": day.isoformat(), "closed": closed, "closed_reason": reason,
         "half_day": half is not None, "state": "ok", "windows": windows, "note": note, "source_text": src,
         "fault_text": None}
    p.update(_extras(data, x, day, reason, half, base, windows))
    return p
