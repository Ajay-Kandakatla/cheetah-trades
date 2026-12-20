"""📝 Surge and breakout notes on the 🏎️ Dual Momentum charts (2026-12-20) — WP be-chart tests 1-32.

Ajay 2026-12-20: "On all the DUAL MOMENTUM stocks can you add when there are breakouts and rapid. Add a small
note on charts like Quallmaggie does. if they are tied to earning reports or analyst rating or theme related
increase. ... huge surges of 20 to 30% in a month or sometimes a week... like SLS had one recently and NTSK also"

Pins `chart_maps/dm_surges.py`: the surge rule (his 20% floor, a week / a month from `rotation.tracker`, the
interval union), breakouts through `sepa.volume.breakout_points` verbatim, item ROLES by reaction day (only a
START item can be the word), the serving caps, the theme part, the coverage / gap line, the tile and board
blocks, the rules lines, and `build` (never raises, never fetches). Positive AND negative cases. Sources are
injected; the conftest refuses Mongo.
"""
from __future__ import annotations

import inspect
import json
import random
import re
import socket
import statistics
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from chart_maps import board as B
from chart_maps import dm_surges as DS
from chart_maps import fallen_catalysts as FC
from rotation import tracker as T
from sepa import universe as U
from sepa import volume as V

ET = ZoneInfo("America/New_York")
BACKEND = Path(__file__).resolve().parents[1]
SYM = "NTSKX"
_BANNED = re.compile(r"because|caused|bounc|signal|buy|entry", re.I)


# ── fixtures ─────────────────────────────────────────────────────────────────────────────────────────
def _days(n, start="2025-01-02"):
    return [d.strftime("%Y-%m-%d") for d in pd.bdate_range(start, periods=n)]


def _series(flat=30, rise=22, total=40.0, after=10, base=100.0):
    """`flat` bars at `base`, then `rise` sessions climbing evenly to base*(1+total%), then `after` flat
    bars a little under the high (so the high is not the last bar unless after == 0)."""
    c = [base] * flat
    top = base * (1 + total / 100.0)
    for k in range(1, rise + 1):
        c.append(base + (top - base) * k / rise)
    c += [top * 0.97] * after
    return c


def _run22():
    """ONE 22-session surge (+88%) with 10 flat bars after it."""
    days = _days(62)
    closes = _series(flat=30, rise=22, total=88.0, after=10)
    runs = DS.find_surges(days, closes)
    assert len(runs) == 1
    return days, closes, runs[0]


def _src(**by_kind):
    """A `FC.load`-shaped source: every TAG_KIND (plus index / model) readable, items for SYM."""
    out = {}
    for k in FC.PRIORITY:
        items = by_kind.get(k) or []
        out[k] = {"available": True, "error": None, "by_sym": {SYM: list(items)} if items else {},
                  "names": 1 if items else 0, "first": None, "last": None}
    return out


def _earn(d, when=None, eps=0.5):
    return FC.earnings_item({"date": d, "when": when, "eps_actual": eps, "eps_estimate": 0.4})


def _analyst(d, action="up"):
    return FC.analyst_item({"date": d, "firm": "Firm", "action": action, "from_grade": "Hold",
                            "to_grade": "Buy"})


def _medical(d, hour_utc=14):
    return FC.medical_item({"published_at": f"{d}T{hour_utc:02d}:00:00Z", "label": "Phase 3 topline positive",
                            "url": "https://example.org/m"})


def _news(d, title="Company files a report", hour_et=10):
    ts = datetime.fromisoformat(f"{d}T{hour_et:02d}:30:00").replace(tzinfo=ET).timestamp()
    return FC.news_item({"et_date": d, "title": title, "source": "Wire", "published": ts,
                         "url": "https://example.org/n"})


def _filing(d):
    return FC.filing_items({"eightk": {"filing_date": d, "items": ["8.01"], "url": "https://sec.example/x"}})[0]


def _frame(closes, days=None, vols=None):
    days = days or _days(len(closes))
    idx = pd.to_datetime(days)
    c = pd.Series(closes, index=idx, dtype=float)
    return pd.DataFrame({"open": c, "high": c * 1.01, "low": c * 0.99, "close": c,
                         "volume": vols if vols is not None else [1_000_000.0] * len(c)}, index=idx)


def _note(run, days, src, *, sector=None, closes=None):
    return DS.note_for(SYM, run, days, src, sector, closes or {}, DS.coverage(SYM, src))


# ── 1-11: the surge rule ─────────────────────────────────────────────────────────────────────────────
def test_01_exactly_twenty_inside_a_week_is_a_fast_surge():
    days = _days(8)
    closes = [100.0, 100.0, 104.0, 108.0, 112.0, 120.0, 119.0, 118.0]
    assert (120 / 100 - 1) * 100 < 20.0            # the float trap the allowance exists for
    runs = DS.find_surges(days, closes)
    assert len(runs) == 1
    r = runs[0]
    assert r["pct"] == 20.0 and r["fast"] is True and r["sessions"] == 4
    assert r["base_date"] == days[1] and r["date"] == days[2] and r["high_date"] == days[5]


def test_02_NEG_nineteen_point_nine_in_a_week_and_in_a_month_is_no_surge():
    assert DS.find_surges(_days(8), [100.0, 100.0, 105.0, 110.0, 119.9, 119.0, 118.0, 117.0]) == []
    assert DS.find_surges(_days(40), _series(flat=10, rise=21, total=19.9, after=9)) == []


def test_03_twentyfive_over_a_month_with_no_fast_week_is_one_slow_surge():
    closes = _series(flat=10, rise=21, total=25.0, after=9)
    runs = DS.find_surges(_days(len(closes)), closes)
    assert len(runs) == 1 and runs[0]["fast"] is False
    assert runs[0]["pct"] == 25.0 and runs[0]["sessions"] == 21


def test_04_NEG_twentyfive_spread_over_forty_sessions_is_no_surge():
    closes = _series(flat=10, rise=40, total=25.0, after=5)
    assert DS.find_surges(_days(len(closes)), closes) == []


def test_05_overlapping_stretches_are_one_surge_far_apart_are_two():
    a = [100.0] * 5 + [110.0, 125.0, 130.0, 140.0, 160.0] + [158.0] * 3
    runs = DS.find_surges(_days(len(a)), a)
    assert len(runs) == 1 and runs[0]["pct"] == 60.0
    b = [100.0] * 5 + [130.0] + [128.0] * 30 + [160.0] + [158.0] * 5
    runs = DS.find_surges(_days(len(b)), b)
    assert len(runs) == 2
    assert runs[0]["high_i"] < runs[1]["base_i"]


def test_05b_the_union_sorts_windows_before_merging():
    closes = [100, 115, 110, 121, 115, 112, 135, 133]
    days = _days(len(closes))
    runs = DS.find_surges(days, closes)
    assert len(runs) == 1
    r = runs[0]
    assert r["pct"] == 35.0 and r["sessions"] == 6 and r["base_i"] == 0 and r["high_i"] == 6
    assert r["date"] == days[1]


def test_05c_NEG_no_two_surges_ever_share_a_bar_on_random_walks():
    rng = random.Random(20261220)
    for _ in range(200):
        c, x = [], 50.0
        for _k in range(300):
            x *= 1.0 + rng.gauss(0.002, 0.06)
            c.append(max(x, 0.5))
        runs = DS.find_surges(_days(len(c)), c)
        for prev, nxt in zip(runs, runs[1:]):
            assert prev["high_i"] < nxt["base_i"]
        for r in runs:
            assert r["pct"] >= DS.SURGE_MIN_PCT - 1e-9 and r["base_i"] < r["high_i"]


def test_06_one_session_jump_then_flat_is_one_one_session_surge():
    closes = [7.47] * 10 + [19.15] * 22
    days = _days(len(closes))
    runs = DS.find_surges(days, closes)
    assert len(runs) == 1
    r = runs[0]
    assert r["sessions"] == 1 and r["date"] == days[10] and r["pct"] == 156.4 and r["fast"] is True


def test_07_open_only_when_the_high_is_the_last_bar():
    closes = _series(flat=10, rise=10, total=40.0, after=0)
    assert DS.find_surges(_days(len(closes)), closes)[0]["open"] is True
    closes = _series(flat=10, rise=10, total=40.0, after=3)
    assert DS.find_surges(_days(len(closes)), closes)[0]["open"] is False


def test_08_NEG_empty_short_none_and_a_hole_never_raise_or_bridge():
    assert DS.find_surges([], []) == []
    assert DS.find_surges(["2026-01-02"], [100.0]) == []
    assert DS.find_surges(None, None) == []
    assert DS.find_surges(_days(5), [100.0, 100.0, float("nan"), 125.0, 125.0]) == []
    assert DS.find_surges(_days(5), [100.0, 100.0, None, 125.0, 125.0]) == []
    assert DS.find_surges(_days(5), [100.0, 0.0, 125.0, 125.0, 125.0]) == []
    # after the hole a real surge still counts
    runs = DS.find_surges(_days(6), [100.0, float("nan"), 100.0, 130.0, 130.0, 129.0])
    assert len(runs) == 1 and runs[0]["base_i"] == 2


def test_09_NEG_a_surge_before_the_lookback_is_dropped_and_older_bars_change_nothing():
    core = _series(flat=30, rise=10, total=50.0, after=40)
    runs = DS.find_surges(_days(len(core)), core)
    assert len(runs) == 1
    assert DS.find_surges(_days(len(core)), core, lookback=40) == []
    padded = [100.0] * 300 + core
    days = _days(len(padded))
    runs2 = DS.find_surges(days, padded)
    assert len(runs2) == 1
    keep = ("pct", "sessions", "fast", "open", "base_close", "high_close")
    assert {k: runs[0][k] for k in keep} == {k: runs2[0][k] for k in keep}
    assert runs2[0]["base_i"] == runs[0]["base_i"] + 300


def test_10_NEG_todays_unfinished_bar_never_makes_a_surge():
    closes = [100.0] * 80 + [150.0]
    days = _days(len(closes), start="2026-08-20")
    today = days[-1]
    frame = _frame(closes, days)
    y, m, d = (int(x) for x in today.split("-"))
    in_session = datetime(y, m, d, 11, 0, tzinfo=ET)
    after_close = datetime(y, m, d, 17, 0, tzinfo=ET)
    kw = dict(frames_fn=lambda syms: {s: frame for s in syms if s == SYM},
              profiles_fn=lambda syms: {}, load_fn=lambda syms, **k: _src())
    live = DS.build([SYM], now_et=in_session, **kw)
    assert live["by_sym"][SYM]["runs"] == [] and live["by_sym"][SYM]["as_of"] == days[-2]
    done = DS.build([SYM], now_et=after_close, **kw)
    assert len(done["by_sym"][SYM]["runs"]) == 1 and done["by_sym"][SYM]["runs"][0]["date"] == today


def test_11_iso_equals_the_board_and_volume_formatters():
    for ts in (pd.Timestamp("2026-12-07 02:00"), pd.Timestamp("2026-12-07 02:00", tz="UTC"),
               pd.Timestamp("2026-03-09"), "2026-03-09T00:00:00"):
        assert DS._iso(ts) == B._row_date(ts) == V._date_str(ts)
    assert DS._iso(pd.Timestamp("2026-12-07 02:00")) == "2026-12-07"


# ── 12: breakouts ────────────────────────────────────────────────────────────────────────────────────
def test_12_breakouts_through_the_engine_once_per_name_with_the_closed_frame(monkeypatch):
    calls = []
    real = V.breakout_points

    def spy(df, *a, **k):
        calls.append((len(df), DS._iso(df.index[-1]), a, k))
        return real(df, *a, **k)

    monkeypatch.setattr(V, "breakout_points", spy)
    closes = [100.0] * 70 + [101.0, 104.0, 110.0] + [110.0] * 5
    vols = [1e6] * 72 + [5e6] + [1e6] * 5
    days = _days(len(closes), start="2026-06-01")
    frame = _frame(closes, days, vols)
    y, m, d = (int(x) for x in days[-1].split("-"))
    got = DS.build([SYM, "OTHER"], now_et=datetime(y, m, d, 11, 0, tzinfo=ET),
                   frames_fn=lambda syms: {SYM: frame, "OTHER": frame} if SYM in syms else {},
                   profiles_fn=lambda syms: {}, load_fn=lambda syms, **k: _src())
    assert len(calls) == 2 and all(c[0] == len(closes) - 1 and c[1] == days[-2] for c in calls)
    assert all(c[2] == () and c[3] == {} for c in calls)
    bos = got["by_sym"][SYM]["breakouts"]
    assert [b["date"] for b in bos] == [days[72]]
    assert bos[0]["text"].startswith(f"breakout {days[72]} · close 110.00 · volume ")
    assert bos[0]["text"].endswith(DS.BREAKOUT_AVG_WORDS)


def test_12_source_pins_and_the_legend_matches_the_engine():
    src = (BACKEND / "chart_maps" / "dm_surges.py").read_text(encoding="utf-8")
    assert "rolling(" not in src and "1.5 *" not in src
    eng = inspect.getsource(V.breakout_series)
    assert "1.5 * vol_avg50" in eng and "rolling(50)" in eng and "rolling(21).max().shift(1)" in eng
    assert "prior 21-session closing high" in DS.BREAKOUT_LEGEND
    assert "1.5×" in DS.BREAKOUT_LEGEND and DS.BREAKOUT_AVG_WORDS in DS.BREAKOUT_LEGEND
    assert "50-day" in DS.BREAKOUT_AVG_WORDS and "upper half" in DS.BREAKOUT_LEGEND


def test_12_NEG_a_breakout_with_no_volume_average_has_no_multiple():
    t = DS.breakout_text({"date": "2026-12-03", "close": 27.45, "vol_ratio": None})
    assert t == "breakout 2026-12-03 · close 27.45" and "×" not in t
    t = DS.breakout_text({"date": "2026-12-03", "close": 27.45, "vol_ratio": 4.04})
    assert t == "breakout 2026-12-03 · close 27.45 · volume 4.04× its 50-day average"


# ── 13-24: roles and words ───────────────────────────────────────────────────────────────────────────
def test_13_earnings_after_the_close_on_the_base_day_is_the_start_word():
    days, _c, run = _run22()
    n = _note(run, days, _src(earnings=[_earn(run["base_date"], "AMC")]))
    assert n["start_kind"] == "earnings" and n["word"] == "earnings"
    assert [i["role"] for i in n["items"]] == ["start"] and "mark" not in n["items"][0]
    assert n["start_line"] == f"At the start ({run['base_date']} to {run['date']}): 1 dated on file."


def test_14_NEG_earnings_two_sessions_before_the_base_day_is_not_an_item():
    days, _c, run = _run22()
    k = days.index(run["base_date"])
    n = _note(run, days, _src(earnings=[_earn(days[k - 2], "AMC")]))
    assert n["items"] == [] and n["start_kind"] is None and n["word"] == ""


def test_15_NEG_a_report_ten_sessions_in_is_a_later_mark_never_the_word():
    days, _c, run = _run22()
    k = days.index(run["date"])
    n = _note(run, days, _src(earnings=[_earn(days[k + 9], "AMC")]))
    assert n["start_kind"] is None and n["word"] == ""
    it = n["items"][0]
    assert it["role"] == "during" and it["mark"] == days[k + 10] and it["word"] == "earnings"
    assert n["during_line"] == f"Later inside the surge (to {run['high_date']}): 1 dated on file."
    assert "no tagged cause" in n["start_line"]


def test_16_NEG_an_item_on_the_first_session_after_the_close_reacts_on_the_second():
    days, _c, run = _run22()
    k = days.index(run["date"])
    for item in (_earn(run["date"], "AMC"), _medical(run["date"], hour_utc=22)):
        n = _note(run, days, _src(**{item["kind"]: [item]}))
        assert n["start_kind"] is None and n["word"] == ""
        assert n["items"][0]["role"] == "during" and n["items"][0]["mark"] == days[k + 1]
    # a Saturday headline reacts on Monday
    sat = "2025-03-01"
    assert pd.Timestamp(sat).day_name() == "Saturday"
    assert DS.reaction_day(_news(sat), days) == "2025-03-03"
    assert DS.reaction_day(_earn(days[3], "AMC"), days) == days[4]
    assert DS.reaction_day(_earn(days[3], "BMO"), days) == days[3]
    assert DS.reaction_day(_earn("2030-01-01"), days) is None


def test_17_NEG_earnings_after_the_close_on_the_high_day_is_after_the_high():
    days, _c, run = _run22()
    n = _note(run, days, _src(earnings=[_earn(run["high_date"], "AMC")]))
    it = n["items"][0]
    assert it["role"] == "after" and it["text"].startswith("after the high: ")
    assert "mark" not in it and n["start_kind"] is None and n["word"] == ""
    assert n["during_line"] == ""


def test_18_the_start_word_order():
    days, _c, run = _run22()
    d = run["date"]
    n = _note(run, days, _src(earnings=[_earn(d)], analyst=[_analyst(d, "up")], medical=[_medical(d)]))
    assert n["start_kind"] == "earnings"
    n = _note(run, days, _src(analyst=[_analyst(d, "up")], medical=[_medical(d)]))
    assert n["start_kind"] == "analyst" and n["word"] == "analyst"
    n = _note(run, days, _src(medical=[_medical(d)]))
    assert n["start_kind"] == "medical" and n["word"] == "medical"
    n = _note(run, days, _src(filing=[_filing(d)]))
    assert n["start_kind"] == "filing" and n["word"] == "8-K"


def test_19_NEG_a_headline_is_never_a_word_nor_a_mark():
    days, _c, run = _run22()
    k = days.index(run["date"])
    n = _note(run, days, _src(news=[_news(run["date"])]))
    assert n["word"] == "" and n["start_kind"] is None
    assert [(i["role"], i["kind"]) for i in n["items"]] == [("start", "news")]
    assert n["start_line"].endswith("1 dated on file.")
    n = _note(run, days, _src(news=[_news(days[k + 5])]))
    assert n["items"][0]["role"] == "during" and "mark" not in n["items"][0]
    assert "word" not in n["items"][0]


def test_20_NEG_a_maintained_rating_is_not_the_word_a_change_is(monkeypatch):
    days, _c, run = _run22()
    d = run["date"]
    for act in ("main", "reit"):
        n = _note(run, days, _src(analyst=[_analyst(d, act)]))
        assert n["start_kind"] is None and n["word"] == ""
        assert [(i["role"], i["kind"]) for i in n["items"]] == [("start", "analyst")]
    for act in ("init", "up", "down"):
        assert _note(run, days, _src(analyst=[_analyst(d, act)]))["start_kind"] == "analyst"
    monkeypatch.setattr(DS, "ANALYST_WORD_ACTIONS", None)
    assert _note(run, days, _src(analyst=[_analyst(d, "main")]))["start_kind"] == "analyst"


def test_21_NEG_index_removals_and_model_reads_never_appear():
    days, _c, run = _run22()
    d = run["date"]
    idx = FC.index_item({"date": d, "index": "S&P 600"})
    model = FC.model_item({"date": d, "bear": "a cached model sentence"}, "news_two_sided")
    n = _note(run, days, _src(index=[idx], model=[model]))
    assert n["items"] == [] and n["start_kind"] is None
    assert all(i["kind"] in DS.TAG_KINDS for i in n["items"])


def test_22_NEG_nothing_on_file():
    days, _c, run = _run22()
    n = _note(run, days, _src())
    assert "no tagged cause" in n["start_line"] and n["word"] == "" and n["during_line"] == ""
    assert n["items"] == [] and n["items_more"] == {"start": 0, "during": 0, "after": 0}


def test_23_event_marks_off_drops_marks_markers_and_line_four(monkeypatch):
    days, _c, run = _run22()
    k = days.index(run["date"])
    src = _src(earnings=[_earn(days[k + 9], "AMC")])
    on = _note(run, days, src)
    assert on["items"][0]["mark"] == days[k + 10]
    blk = DS.tile_block({"runs": [on], "breakouts": [], "bars": len(days), "as_of": days[-1]},
                        first_bar=days[0], last_bar=days[-1])
    assert {"date": days[k + 10], "kind": DS.EVENT_KIND} in blk["markers"]
    n_lines = len(DS.rules_lines())
    monkeypatch.setattr(DS, "EVENT_MARKS", False)
    off = _note(run, days, src)
    assert all("mark" not in i and "word" not in i for i in off["items"])
    blk = DS.tile_block({"runs": [off], "breakouts": [], "bars": len(days), "as_of": days[-1]},
                        first_bar=days[0], last_bar=days[-1])
    assert not [m for m in blk["markers"] if m["kind"] == DS.EVENT_KIND]
    lines = DS.rules_lines()
    assert len(lines) == n_lines - 1 and not any("small word on a later bar" in x for x in lines)


def test_24_serving_caps_and_the_one_per_bar_rule():
    days, _c, run = _run22()
    k = days.index(run["date"])
    news = [_news(days[k + 1 + i], title=f"Headline number {i}") for i in range(7)]
    rated = [_analyst(days[k + 12], "up"), _analyst(days[k + 12], "init")]
    n = _note(run, days, _src(news=news, earnings=[_earn(days[k + 15], "BMO")], analyst=rated))
    during = [i for i in n["items"] if i["role"] == "during"]
    heads = [i for i in during if i["kind"] == "news"]
    assert len(heads) == DS.NOTE_ITEMS_MAX
    assert [i["kind"] for i in during if "mark" in i] == ["analyst", "earnings"]
    assert n["items_more"]["during"] == (7 - DS.NOTE_ITEMS_MAX) + 1
    assert [i for i in during if i["kind"] == "earnings"][0]["mark"] == days[k + 15]
    # without the two rating changes the count is the headlines only
    n = _note(run, days, _src(news=news, earnings=[_earn(days[k + 15], "BMO")]))
    assert n["items_more"]["during"] == 4
    assert any(i["kind"] == "earnings" for i in n["items"])
    for it in n["items"]:
        assert set(it) <= {"role", "kind", "date", "text", "url", "mark", "word"}


# ── 25-27: theme, coverage, words ────────────────────────────────────────────────────────────────────
def _quantum():
    sym = "IONQ"
    assert U.THEME_BY_TICKER.get(sym) == "quantum"
    members = [m for m in U.THEME_UNIVERSE["quantum"] if m != sym]
    assert len(members) >= 3
    return sym, members


def test_25_theme_note_only_for_a_rise_that_prints_and_the_name_left_out():
    sym, members = _quantum()
    lo, hi = "2026-11-17", "2026-12-18"

    def closes(rets, own=500.0):
        cb = {m: {lo: 100.0, hi: 100.0 * (1 + r / 100.0)} for m, r in zip(members, rets)}
        cb[sym] = {lo: 100.0, hi: 100.0 * (1 + own / 100.0)}
        return cb

    rets = [30.0, 40.0, 50.0] + [40.0] * (len(members) - 3)
    g = DS.group_span(sym, lo, hi, "Technology", closes(rets))
    assert g["theme"] == "quantum" and g["theme_n"] == len(members)
    assert g["theme_median_pct"] == pytest.approx(statistics.median(rets))
    assert DS.theme_note(g) == "quantum +40%"
    assert "theme quantum median +40.0%" in g["line"] and g["line"].endswith(" over the same sessions")
    down = DS.group_span(sym, lo, hi, None, closes([-5.0] * len(members)))
    assert DS.theme_note(down) == "" and "theme quantum median −5.0%" in down["line"]
    flat = DS.group_span(sym, lo, hi, None, closes([0.3] * len(members)))
    assert flat["theme_median_pct"] == pytest.approx(0.3) and DS.theme_note(flat) == ""
    cb = closes([10.0] * len(members))
    cb[members[0]] = {lo: 100.0}                      # missing the high date
    assert DS.group_span(sym, lo, hi, None, cb)["theme_n"] == len(members) - 1
    assert DS.theme_note(DS.group_span("NOROSTERX", lo, hi, None, cb)) == ""
    assert DS.theme_note({"theme": "ai_semis", "theme_median_pct": 18.2}) == "ai semis +18%"
    etf = DS.group_span(sym, lo, hi, "Technology",
                        {"XLK": {lo: 100.0, hi: 103.1}, T.BENCHMARK: {lo: 100.0, hi: 99.7}})
    assert etf["line"] == "XLK +3.1% · RSP −0.3% over the same sessions"


def test_26_coverage_and_the_gap_line():
    days, _c, run = _run22()
    k = days.index(run["date"])
    later_news = _news(days[k + 3])
    old_report = _earn(days[2], "BMO")
    src = _src(news=[later_news], earnings=[old_report])
    src["news"]["first"] = "2016-01-04"                     # the SOURCE's first says nothing
    src["filing"] = {"available": False, "error": "x", "by_sym": {}, "names": 0, "first": None,
                     "last": None}
    cov = DS.coverage(SYM, src)
    assert cov["news"] == {"available": True, "n": 1, "first": later_news["date"], "last": later_news["date"]}
    n = _note(run, days, src)
    g = n["gaps_line"]
    assert g.startswith("Not covered at the start — ")
    assert f"news: first on file {later_news['date']}" in g
    assert f"earnings: last on file {old_report['date']}" in g
    assert "8-K / offering: source unreadable" in g
    assert "none for this name: analyst action, medical" in g
    # NEG a kind with a start item gets no part; a name whose own dates span the start gets none
    src2 = _src(earnings=[_earn(run["date"]), _earn(days[2])],
                news=[_news(days[k - 5]), _news(days[k + 5])])
    g2 = _note(run, days, src2)["gaps_line"]
    assert "earnings" not in g2 and "news" not in g2
    full = _src(**{kind: [it] for kind, it in (("earnings", _earn(run["date"])),
                                                ("analyst", _analyst(run["date"])),
                                                ("medical", _medical(run["date"])),
                                                ("filing", _filing(run["date"])),
                                                ("news", _news(run["date"])))})
    assert _note(run, days, full)["gaps_line"] == ""


def _strings(obj, *, skip=("text", "url")):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in skip:
                continue
            yield from _strings(v, skip=skip)
    elif isinstance(obj, list):
        for v in obj:
            yield from _strings(v, skip=skip)
    elif isinstance(obj, str):
        yield obj


def test_27_NEG_no_composed_string_says_a_banned_word_and_stored_text_passes_unchanged():
    days, _c, run = _run22()
    k = days.index(run["date"])
    buy = _news(days[k + 2], title="Is NTSKX a Buy After Earnings?")
    src = _src(news=[buy], earnings=[_earn(days[k + 9], "AMC")], analyst=[_analyst(days[k], "main")])
    n = _note(run, days, src)
    notes = {"as_of": days[-1], "lookback_bars": DS.LOOKBACK,
             "by_sym": {SYM: {"runs": [n], "breakouts": [{"date": days[k], "text": "breakout x"}],
                              "bars": len(days), "as_of": days[-1]}},
             "sources": DS._sources(src, [SYM]),
             "counts": {"names": 1, "surges": 1, "start_word": 0, "later_only": 1, "no_word": 0,
                        "breakouts": 1}}
    tb = DS.tile_block(notes["by_sym"][SYM], first_bar=days[0], last_bar=days[-1])
    bb = DS.board_block(notes)
    for blob in (n, tb, bb, DS.rules_lines(), [DS.BREAKOUT_LEGEND, DS.CAVEAT, DS.NO_CAUSE]):
        for s in _strings(blob):
            assert not _BANNED.search(s), s
        json.dumps(blob, allow_nan=False)
    served = [i for i in n["items"] if i["kind"] == "news"][0]
    assert served["text"] == buy["text"] and "Buy" in served["text"]
    src_txt = (BACKEND / "chart_maps" / "dm_surges.py").read_text(encoding="utf-8")
    assert not re.search(r"because|bounce", src_txt, re.I)


# ── 28-30: the served blocks ─────────────────────────────────────────────────────────────────────────
def _keys(obj):
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from _keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _keys(v)


def _two_runs():
    """An older surge left of a 40-bar chart that runs into it, and a newer one on it."""
    closes = ([100.0] * 30 + [100.0 + 5 * i for i in range(1, 9)] + [139.0] * 30
              + [150.0 + 10 * i for i in range(1, 7)] + [205.0] * 30)
    days = _days(len(closes))
    runs = DS.find_surges(days, closes)
    return days, closes, runs


def test_28_NEG_no_title_tag_or_group_key_and_markers_are_date_and_kind_only():
    days, _c, run = _run22()
    k = days.index(run["date"])
    src = _src(earnings=[_earn(days[k + 9], "AMC")], news=[_news(run["date"])])
    n = _note(run, days, src)
    notes = {"runs": [n], "breakouts": [{"date": days[k], "text": "breakout"}], "bars": len(days),
             "as_of": days[-1]}
    tb = DS.tile_block(notes, first_bar=days[0], last_bar=days[-1])
    for d in _keys(tb):
        assert not {"title", "tag", "group"} & set(d), d
    assert tb["markers"] and all(set(m) == {"date", "kind"} for m in tb["markers"])
    for d in _keys(n):
        assert not {"title", "tag", "group"} & set(d)


def test_29_tile_block_in_window_one_line_window_note_and_copies():
    days, _c, runs = _two_runs()
    assert len(runs) == 2
    older, newer = runs
    k = days.index(newer["date"])
    src = _src(earnings=[_earn(days[k + 2], "AMC")])
    notes = [_note(newer, days, src), _note(older, days, src)]
    sym_notes = {"runs": notes, "breakouts": [{"date": days[k], "text": "breakout a"},
                                             {"date": days[5], "text": "breakout b"}],
                 "bars": len(days), "as_of": days[-1]}
    first_bar = days[days.index(older["date"]) + 2]
    assert older["date"] < first_bar <= older["high_date"]
    snap = json.dumps(sym_notes, sort_keys=True)
    got = DS.tile_block(sym_notes, first_bar=first_bar, last_bar=days[-1])
    blk, markers = got["block"], got["markers"]
    full, line = blk["runs"]
    assert full["in_window"] is True and "items" in full and full["gaps_line"] is not None
    assert line["in_window"] is False and set(line) == set(DS.LINE_KEYS) and "items" not in line
    assert markers == [{"date": newer["date"], "kind": DS.SURGE_KIND},
                       {"date": days[k + 3], "kind": DS.EVENT_KIND},
                       {"date": days[k], "kind": DS.BREAKOUT_KIND}]
    assert [b["in_window"] for b in blk["breakouts"]] == [True, False]
    assert blk["window_note"] == (f"1 surge began before this chart's first bar ({first_bar}); "
                                  "1 of them runs into it. Window: 1 year draws them.")
    assert blk["runs_line"].startswith(f"{DS.MARK} 2 surges of +20% or more in {len(days)} sessions — latest ")
    assert blk["breakouts_line"] == f"2 breakouts — latest {days[k]}"
    assert blk["caveat"] == DS.CAVEAT and blk["lookback_bars"] == min(DS.LOOKBACK, len(days))
    # copies: mutating the served block leaves the notes alone
    full["items"][0]["text"] = "TAMPERED"
    full["head"] = "TAMPERED"
    line["label"] = "TAMPERED"
    blk["breakouts"][0]["text"] = "TAMPERED"
    assert json.dumps(sym_notes, sort_keys=True) == snap
    # whole chart: no window note
    assert DS.tile_block(sym_notes, first_bar=days[0], last_bar=days[-1])["block"]["window_note"] is None
    # NEG empty names
    assert DS.tile_block(None, first_bar=days[0], last_bar=days[-1]) is None
    assert DS.tile_block({"runs": [], "breakouts": []}, first_bar=days[0], last_bar=days[-1]) is None


def test_29b_NEG_a_surge_left_of_the_chart_draws_no_marker_of_either_kind():
    days, _c, run = _run22()
    k = days.index(run["date"])
    n = _note(run, days, _src(earnings=[_earn(days[k + 9], "AMC")]))
    got = DS.tile_block({"runs": [n], "breakouts": [], "bars": len(days), "as_of": days[-1]},
                        first_bar=days[k + 1], last_bar=days[-1])
    assert got["markers"] == [] and got["block"]["runs"][0]["in_window"] is False


def test_30_rules_lines_read_the_constants(monkeypatch):
    for name, val in (("SURGE_MIN_PCT", 37.5), ("SURGE_WEEK", 7), ("SURGE_MONTH", 23),
                      ("TAG_BEFORE", 3), ("LOOKBACK", 301)):
        monkeypatch.setattr(DS, name, val)
    text = " ".join(DS.rules_lines())
    for frag in ("37.5% or more", "7 sessions (a week)", "23 sessions (a month)",
                 "3 session before", "last 301 sessions"):
        assert frag in text, frag
    assert len(DS.rules_lines()) <= 8
    # the sentence inside FC.POSSIBLE_NOTE (there it ends in ";" before the next clause)
    assert DS.CAVEAT.endswith(".") and DS.CAVEAT[:-1] in FC.POSSIBLE_NOTE
    assert DS.rules_lines()[-1] == DS.UNMEASURED_LINE


# ── 31-32: build ─────────────────────────────────────────────────────────────────────────────────────
def test_31_NEG_build_with_nothing_injected_under_the_mongo_refuser(monkeypatch):
    connects = []
    real_connect = socket.socket.connect

    def spy(self, addr):
        connects.append(addr)
        return real_connect(self, addr)

    monkeypatch.setattr(socket.socket, "connect", spy)
    got = DS.build(["AAA", "BBB"])
    assert got["by_sym"] == {} and got["counts"]["surges"] == 0
    assert connects == []
    json.dumps(got, allow_nan=False)
    assert DS.build(None)["by_sym"] == {}
    assert DS.build(["AAA"], frames_fn=lambda s: (_ for _ in ()).throw(RuntimeError("x")))["by_sym"] == {}


def test_32_build_counts_and_sources():
    days, closes, runs = _two_runs()
    older, newer = runs
    k = days.index(newer["date"])
    frame = _frame(closes, days)
    flat = _frame([50.0] * len(days), days)
    load_calls = []

    def load(syms, **kw):
        load_calls.append((list(syms), sorted(kw)))
        src = _src(earnings=[_earn(days[k + 2], "AMC")], medical=[_medical(older["date"])])
        src["earnings"]["by_sym"]["FLAT"] = [_earn(days[3])]
        return src

    y, m, d = (int(x) for x in days[-1].split("-"))
    got = DS.build([SYM, "FLAT", "NOFRAME"], now_et=datetime(y, m, d, 17, 0, tzinfo=ET),
                   frames_fn=lambda s: {k2: v for k2, v in {SYM: frame, "FLAT": flat}.items() if k2 in s},
                   profiles_fn=lambda s: {SYM: {"name": "X", "sector": "Technology"}}, load_fn=load)
    assert load_calls == [([ "FLAT", SYM], ["names", "readers"])]
    c = got["counts"]
    assert c["surges"] == 2 and c["start_word"] + c["later_only"] + c["no_word"] == c["surges"]
    assert c["start_word"] == 1 and c["later_only"] == 1 and c["names"] == 2
    assert set(got["by_sym"]) == {SYM, "FLAT"} and got["by_sym"]["FLAT"]["runs"] == []
    assert [r["date"] for r in got["by_sym"][SYM]["runs"]] == [newer["date"], older["date"]]
    earn = next(s for s in got["sources"] if s["key"] == "earnings")
    assert earn["names"] == 2 and earn["first_median"] == statistics.median_low(
        sorted([days[k + 2], days[3]]))
    assert earn["last"] == days[k + 2]
    assert [s["key"] for s in got["sources"]] == list(DS.TAG_KINDS)
    assert got["as_of"] == days[-1] and isinstance(got["build_ms"], float)
    json.dumps(got, allow_nan=False)
    bb = DS.board_block(got)
    assert bb["counts_line"].startswith("2 surges on 2 names in ")
    assert bb["sources_line"].startswith("On file — earnings: 2 names, newest ")
    assert bb["lines"] == DS.rules_lines() and bb["headline"].startswith(DS.MARK)
    assert DS.board_block(None) is None and DS.board_block({"by_sym": {}}) is None


def test_32b_the_earnings_history_reader_prefers_reports_map(monkeypatch):
    from sepa import earnings_watch as EW
    monkeypatch.setattr(EW, "reports_map", lambda syms: {"A": [{"date": "2026-12-02"}, {"date": "2026-09-02"}]},
                        raising=False)
    monkeypatch.setattr(EW, "last_report_map", lambda syms: {"A": {"date": "2026-12-02"}})
    assert len(DS._earnings_history(["A"], {}, None)["A"]) == 2
    monkeypatch.delattr(EW, "reports_map")
    assert DS._earnings_history(["A"], {}, None) == {"A": {"date": "2026-12-02"}}
    its = FC._items_of("earnings", {"A": [{"date": "2026-12-02", "when": "AMC"}, {"date": "2026-09-02"}]},
                       ["A"], {})
    assert [i["date"] for i in its["A"]] == ["2026-12-02", "2026-09-02"]


# ── REFIX 2026-12-20: the window note at Window = 1 year with today's bar drawn ──────────────────────
def _left_of_chart_notes():
    days, _c, runs = _two_runs()
    older, newer = runs
    src = _src()
    sym_notes = {"runs": [_note(newer, days, src), _note(older, days, src)], "breakouts": [],
                 "bars": len(days), "as_of": days[-1]}
    first_bar = days[days.index(older["date"]) + 2]
    return sym_notes, first_bar, days[-1]


def test_29c_a_chart_already_drawing_the_lookback_drops_the_window_sentence():
    sym_notes, fb, lb = _left_of_chart_notes()
    want = f"1 surge began before this chart's first bar ({fb}); 1 of them runs into it."
    for n in (DS.LOOKBACK, DS.LOOKBACK + 1, DS.LOOKBACK + 40):
        got = DS.tile_block(sym_notes, first_bar=fb, last_bar=lb, drawn_bars=n)
        assert got["block"]["window_note"] == want, n
        assert "Window:" not in got["block"]["window_note"]
        older = sym_notes["runs"][1]["date"]
        assert older < fb and all(m["date"] != older for m in got["markers"])


def test_29d_NEG_a_shorter_chart_or_an_unknown_length_keeps_the_window_sentence():
    sym_notes, fb, lb = _left_of_chart_notes()
    want = (f"1 surge began before this chart's first bar ({fb}); 1 of them runs into it. "
            "Window: 1 year draws them.")
    for n in (DS.LOOKBACK - 1, 1, 0, None, "x", float("nan")):
        got = DS.tile_block(sym_notes, first_bar=fb, last_bar=lb, drawn_bars=n)
        assert got["block"]["window_note"] == want, n
    assert DS.tile_block(sym_notes, first_bar=fb, last_bar=lb)["block"]["window_note"] == want


def test_29e_NEG_nothing_left_of_a_full_year_chart_is_still_no_note():
    sym_notes, _fb, lb = _left_of_chart_notes()
    first = min(r["date"] for r in sym_notes["runs"])
    got = DS.tile_block(sym_notes, first_bar=first, last_bar=lb, drawn_bars=DS.LOOKBACK)
    assert got["block"]["window_note"] is None
