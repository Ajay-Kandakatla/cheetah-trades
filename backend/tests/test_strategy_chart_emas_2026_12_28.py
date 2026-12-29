"""EMA 9 / 21 / 50 on the SEPA Short Term and Antonacci charts (all-charts spec 2026-12-28 §3.7, package C).

Display only: the three ride their own key, `ema_overlay`; the strategies' own lines, levels, marks and reads do not
move. Every bar here is a formula series and every known answer comes from the loop below. Negative cases say NEGATIVE.
"""
from __future__ import annotations

import copy
import json
import socket
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

from chart_maps import ema_overlay as EO
from sepa.antonacci import build as AB
from sepa.antonacci import ema_columns as EC
from sepa.antonacci import momentum as M
from sepa.short_term import bars as B
from sepa.short_term import charts as CH
from tests import _sst_fixtures as FX
from tests.test_antonacci_timing_2026_12_25 import AS_OF, NOW, PRIOR, SESSIONS, loader, minutes
from tests.test_sst_charts_2026_12_25 import PICKS, _pool_row, _synth_chart

PERIODS = {"ema9": 9, "ema21": 21, "ema50": 50}
TONES = list(PERIODS)
KEY = "ema_overlay"
START, END = date(2025, 6, 2), date(2026, 12, 24)
OK = {"known": True, "blocks": False, "text": None, "possible": []}


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("a test opened a socket")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


def loop(closes, p):
    """The EMA by its own recurrence, seeded on the first close; the first p - 1 values are None."""
    out, v = [], None
    for i, c in enumerate(closes):
        v = c if v is None else v + 2 / (p + 1) * (c - v)
        out.append(v if i >= p - 1 else None)
    return out


def wave(n, base=100.0):
    return [base + 0.3 * i + 7 * ((i * i) % 11) for i in range(n)]


def by_tone(chart):
    return {c["tone"]: c for c in chart[KEY]}


def buckets(df, key):
    """[(last day, last close)] of each calendar bucket, oldest first (not the app's own binning)."""
    out = {}
    for d, c in zip(B._days(df), df["close"].astype(float).tolist()):
        out[key(d)] = (d.isoformat(), c)
    return list(out.values())


def week(d):
    return d.isocalendar()[:2]


def month(d):
    return d.year, d.month


def check(chart, ends, closes, stamp):
    """Every drawn value equals the loop over `closes`, on the bar whose last day is that close's day; None elsewhere."""
    got = by_tone(chart)
    at = {d: i for i, d in enumerate(ends)}
    for tone, p in PERIODS.items():
        full = loop(closes, p)
        want = [None if b.get("dev") or b[stamp] not in at else full[at[b[stamp]]] for b in chart["bars"]]
        if not any(v is not None for v in want):
            assert tone not in got
            continue
        cur = got[tone]
        assert len(cur["values"]) == len(chart["bars"])
        for g, w in zip(cur["values"], want):
            assert (g is None) is (w is None) and (g is None or g == pytest.approx(w, rel=6e-5)), (tone, g, w)
        assert cur["last"] == pytest.approx(full[-1], abs=1e-6)
    return got


# ═══════════════════════════════════════════ SEPA Short Term: each chart's own frame ══════════════════════════════
@pytest.mark.parametrize("rule", ["SST-S5M", "SST-CH-MID", "SST-PP", "SST-BT"])
def test_daily_charts_read_every_closed_session_on_file(rule):
    df, c = _synth_chart(START, END, rule=rule)
    got = check(c, [d.isoformat() for d in B._days(df)], df["close"].tolist(), "t")
    assert c["frame"] == "D" and list(got) == TONES and len(c["bars"]) < len(df)
    assert all(v is not None for cur in got.values() for v in cur["values"]), "the warm-up is before the drawn bars"


@pytest.mark.parametrize("rule", ["SST-5W", "SST-S5W"])
def test_weekly_charts_read_completed_weeks_and_never_days(rule):
    df, c = _synth_chart(START, END, rule=rule)
    wk = buckets(df, week)
    got = check(c, [d for d, _ in wk], [v for _, v in wk], "t1")
    assert c["frame"] == "W" and list(got) == TONES
    days = df["close"].tolist()
    for tone, p in PERIODS.items():
        assert abs(got[tone]["last"] - loop(days, p)[-1]) > 0.01, "a daily average on a weekly chart"


def test_monthly_has_9_and_21_and_NEGATIVE_no_50_from_23_months():
    df, c = _synth_chart(date(2025, 1, 2), END, rule="SST-MO")
    mo = buckets(df, month)[:-1]
    assert len(mo) == 23 == c["ema_read"]["n"]
    got = check(c, [d for d, _ in mo], [v for _, v in mo], "t1")
    assert list(got) == ["ema9", "ema21"]
    assert [v is not None for v in got["ema21"]["values"][-4:]] == [True, True, True, False]


def test_NEGATIVE_the_hollow_unfinished_bar_has_no_value():
    df, c = _synth_chart(START, date(2026, 12, 23), rule="SST-5W")
    wk = buckets(df, week)[:-1]
    got = check(c, [d for d, _ in wk], [v for _, v in wk], "t1")
    assert c["bars"][-1]["dev"] is True and list(got) == TONES
    assert all(cur["values"][-1] is None and cur["values"][-2] is not None for cur in got.values())
    _, m = _synth_chart(START, END, rule="SST-MO")
    assert m["bars"][-1]["dev"] is True and all(cur["values"][-1] is None for cur in m[KEY])


def test_NEGATIVE_the_unfinished_week_moves_no_number():
    """Two last weeks that differ only in the unfinished week's closes serve the same EMAs."""
    days = FX.market_days(START, date(2026, 12, 23))
    cl = wave(len(days))
    got = []
    for bump in (0.0, 40.0):
        closes = [c + (bump if d >= date(2026, 12, 21) else 0.0) for d, c in zip(days, cl)]
        df = FX.synth(days, closes)
        meta = {"frame": df, "cached_at": FX.epoch_et(days[-1], 20)}
        c = CH.chart({"rows": [_pool_row(df, rule="SST-5W")]}, "SST-5W", "SYN", load_fn=lambda s: {"SYN": meta})
        got.append(c["chart"][KEY])
    assert got[0] == got[1] and len(got[0]) == 3


@pytest.mark.parametrize("rule", ["SST-5W", "SST-S5W"])
def test_NEGATIVE_a_dropped_session_starts_the_run_after_it(rule):
    hole = date(2026, 6, 10)
    df, c = _synth_chart(START, END, rule=rule, drop=(hole,))
    after = [x for x in buckets(df, week) if x[0] > "2026-06-14"]
    got = check(c, [d for d, _ in after], [v for _, v in after], "t1")
    assert len(after) == 28 and list(got) == ["ema9", "ema21"]
    first = next(i for i, b in enumerate(c["bars"]) if b["t1"] > "2026-06-14")
    assert first > 0 and got["ema9"]["values"][:first + 8] == [None] * (first + 8)
    assert got["ema9"]["values"][first + 8] is not None


@pytest.mark.parametrize("start,rule,tones", [
    (date(2026, 8, 3), "SST-MO", []), (date(2026, 1, 2), "SST-MO", ["ema9"]), (date(2026, 8, 10), "SST-5W", ["ema9"]),
    (date(2026, 8, 3), "SST-5W", ["ema9", "ema21"]), (date(2026, 12, 15), "SST-S5M", []),
    (date(2026, 12, 1), "SST-S5M", ["ema9"])])
def test_NEGATIVE_a_short_history_leaves_the_line_out_and_says_it_tried(start, rule, tones):
    _, c = _synth_chart(start, END, rule=rule)
    assert [x["tone"] for x in c[KEY]] == tones and KEY in c
    for cur in c[KEY]:
        assert any(v is not None for v in cur["values"])


@pytest.mark.parametrize("rule", sorted(PICKS))
def test_the_line_ends_on_the_number_ema_read_prints(rule):
    _, c = _synth_chart(START, END, rule=rule)
    got = by_tone(c)
    for tone in ("ema9", "ema21"):
        assert (got[tone]["last"] if tone in got else None) == c["ema_read"][tone]
    assert c["ema_read"]["ema9"] is not None
    json.dumps(c, allow_nan=False)


@pytest.mark.parametrize("rule", sorted(PICKS))
def test_the_rules_own_lines_and_the_rest_of_the_reply_do_not_move(rule, monkeypatch):
    _, a = _synth_chart(START, END, rule=rule)
    assert [x["id"] for x in a["lines"]] == PICKS[rule] and not {x["id"] for x in a["lines"]} & set(TONES)
    monkeypatch.setattr(CH, "_ema_overlay", lambda *x: None)
    _, b = _synth_chart(START, END, rule=rule)
    assert KEY in a and KEY not in b
    a.pop(KEY)
    assert json.dumps(a) == json.dumps(b)


def _sst_with(df, load=None, rule="SST-S5M"):
    meta = {"frame": df, "cached_at": FX.epoch_et(B._days(df)[-1], 20)}
    return CH.chart({"rows": [_pool_row(df, rule=rule)]}, rule, "SYN", load_fn=load or (lambda s: {"SYN": meta}))["chart"]


def test_NEGATIVE_a_missing_close_draws_no_line_across_the_hole():
    days = FX.market_days(START, END)
    df = FX.synth(days, wave(len(days)))
    df.iloc[-30, df.columns.get_loc("close")] = float("nan")
    c = _sst_with(df)
    assert c[KEY] == [] and c["ema_read"]["why"] == "a close is missing" and c["bars"]


def test_NEGATIVE_a_fault_leaves_the_key_out_and_the_chart_in(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(EO, "from_closes", boom)
    _, c = _synth_chart(START, END, rule="SST-5W")
    assert KEY not in c and c["bars"] and [x["id"] for x in c["lines"]] == PICKS["SST-5W"]
    assert c["ema_read"]["ema9"] is not None


def test_one_load_and_the_frame_in_hand_is_not_touched():
    days = FX.market_days(START, END)
    df = FX.synth(days, wave(len(days)))
    keep, calls = df.copy(), []
    meta = {"frame": df, "cached_at": FX.epoch_et(days[-1], 20)}
    for rule in ("SST-S5M", "SST-5W", "SST-MO"):
        calls.clear()
        c = _sst_with(df, load=lambda s: calls.append(list(s)) or {"SYN": meta}, rule=rule)
        assert c[KEY] and calls == [["SYN"]]
    assert df.equals(keep)


# ═══════════════════════════════════════════ Antonacci: the daily chart ═══════════════════════════════════════════
def ant(closes, role="etf", end=END, **kw):
    days = FX.market_days(date(2024, 1, 2), end)[-len(closes):]
    df = FX.synth(days, closes)
    return df, AB.chart("SYN", df, FX.market_days(days[0], end), role=role, **kw)


@pytest.mark.parametrize("role", ["etf", "stock"])
def test_antonacci_daily_reads_the_whole_closed_frame(role):
    cl = wave(400)
    df, ch = ant(cl, role=role, levels={"stop": 90.0, "pivot": 120.0} if role == "stock" else None)
    got = check(ch, [d.isoformat() for d in B._days(df)], cl, "d")
    assert list(got) == TONES and len(ch["bars"]) == M.lookback_sessions() < len(cl)
    assert all(v is not None for cur in got.values() for v in cur["values"])
    json.dumps(ch, allow_nan=False)


def test_antonacci_line_ends_on_the_daily_ema_columns_numbers():
    cl = wave(400)
    df, ch = ant(cl, role="stock")
    col = EC.read(df, session=END, close=cl[-1], split=OK)
    got = by_tone(ch)
    assert col["reason"] is None and {t: got[t]["last"] for t in ("ema9", "ema21")} == {t: col[t] for t in ("ema9", "ema21")}


@pytest.mark.parametrize("role", ["etf", "stock"])
def test_antonacci_channel_lines_stop_markers_and_levels_do_not_move(role, monkeypatch):
    kw = {"levels": {"stop": 90.0, "pivot": 120.0}} if role == "stock" else {}
    _, a = ant(wave(400), role=role, **kw)
    monkeypatch.setattr(AB, "_ema_curves", lambda *x: {})
    _, b = ant(wave(400), role=role, **kw)
    assert KEY in a and KEY not in b
    a.pop(KEY)
    assert json.dumps(a) == json.dumps(b)
    assert not set(TONES) & set(a["lines"]) and all(not set(TONES) & set(x) for x in a["bars"])


@pytest.mark.parametrize("n,tones", [(49, ["ema9", "ema21"]), (50, TONES), (20, ["ema9"])])
def test_NEGATIVE_antonacci_short_history_leaves_the_line_out(n, tones):
    df, ch = ant(wave(n))
    got = check(ch, [d.isoformat() for d in B._days(df)], wave(n), "d")
    assert list(got) == tones


def test_NEGATIVE_antonacci_with_no_line_possible_says_it_tried():
    assert ant(wave(8))[1][KEY] == []


@pytest.mark.parametrize("role", ["etf", "stock"])
@pytest.mark.parametrize("bad", [float("nan"), float("inf"), 0.0, -2.0])
@pytest.mark.parametrize("at", [5, -30])
def test_NEGATIVE_antonacci_a_missing_close_draws_no_line_and_agrees_with_the_column(role, bad, at):
    """`at` 5 is before the drawn 12 months, -30 inside them: either way no average is carried across the hole."""
    cl = wave(400)
    cl[at] = bad
    df, ch = ant(cl, role=role)
    col = EC.read(df, session=END, close=cl[-1], split=OK)
    assert (col["ema9"], col["ema21"], col["text"]) == (None, None, "a daily close is missing")
    assert ch[KEY] == [] and ch["bars"] and ch["header"]["as_of"] == END.isoformat()


def test_NEGATIVE_the_shared_attach_refuses_a_missing_close_too():
    """One rule on every daily chart (verification W6, 2026-12-28): `EO.attach` answers `[]` as this chart does."""
    cl = wave(400)
    cl[-30] = float("nan")
    df, _ = ant(cl)
    tile = {"symbol": "SYN", "bars": [{"t": d.isoformat()} for d in B._days(df)]}
    EO.attach(tile, df)
    assert tile[KEY] == []


def test_NEGATIVE_antonacci_no_frame_no_chart_and_a_fault_leaves_the_key_out(monkeypatch):
    assert AB.chart("SYN", None, None, role="etf") is None

    def boom(*a, **k):
        raise RuntimeError("x")
    from chart_maps import board
    monkeypatch.setattr(board, "_ma_series", boom)
    _, ch = ant(wave(120))
    assert KEY not in ch and len(ch["bars"]) == 120


def test_antonacci_frame_in_hand_is_not_touched():
    cl = wave(300)
    days = FX.market_days(date(2024, 1, 2), END)[-300:]
    df = FX.synth(days, cl)
    keep = df.copy()
    assert AB.chart("SYN", df, days, role="etf")[KEY] and df.equals(keep)


# ═══════════════════════════════════════════ Antonacci: the 5-minute timing chart ═════════════════════════════════
BY_DAY = {AS_OF: minutes(AS_OF), PRIOR: minutes(PRIOR, start=(4, 0), end=(19, 59), base=50.0)}


def five_minute_closes(df):
    """The last 1-minute close of every 5-minute bucket from 04:00 ET, oldest first."""
    from zoneinfo import ZoneInfo
    out = {}
    for ts, c, s in zip(df.index, df["close"].tolist(), df["session"].tolist()):
        if s != "closed":
            et = ts.tz_localize("UTC").tz_convert(ZoneInfo("America/New_York"))
            out[(et.date(), et.hour, et.minute // 5)] = c
    return list(out.values())


def test_timing_starts_all_three_from_the_prior_session_and_shows_only_the_drawn_one():
    calls = []
    tb = AB.timing_bars("SYN", now=NOW, load_day=loader(BY_DAY, calls), sessions=SESSIONS)
    prior, today = five_minute_closes(BY_DAY[PRIOR]), five_minute_closes(BY_DAY[AS_OF])
    assert tb["state"] == "ready" and [b["c"] for b in tb["bars"]] == pytest.approx(today, abs=1e-4)
    got = by_tone(tb)
    assert list(got) == TONES
    for tone, p in PERIODS.items():
        want = loop(prior + today, p)[len(prior):]
        assert got[tone]["values"] == pytest.approx(want, rel=6e-5) and None not in got[tone]["values"]
        assert got[tone]["last"] == pytest.approx(want[-1], abs=1e-6)
    assert sorted(calls) == [("SYN", PRIOR), ("SYN", AS_OF)], "the reads of the bars, no more"


def test_NEGATIVE_timing_without_a_prior_session_starts_late_and_never_guesses():
    tb = AB.timing_bars("SYN", now=NOW, load_day=loader({AS_OF: BY_DAY[AS_OF]}), sessions=SESSIONS)
    for tone, p in PERIODS.items():
        vals = by_tone(tb)[tone]["values"]
        assert vals[:p - 1] == [None] * (p - 1) and vals[p - 1] is not None


def test_NEGATIVE_timing_with_too_few_bars_is_an_empty_list():
    tb = AB.timing_bars("SYN", now=NOW, load_day=loader({AS_OF: minutes(AS_OF, end=(4, 29))}), sessions=SESSIONS)
    assert tb["state"] == "ready" and 0 < len(tb["bars"]) < 9 and tb[KEY] == []


BOARD = {"state": "ready", "as_of": "2026-12-24", "cards": [{"symbol": "SYN"}],
         "charts": {"SYN": {"levels": {"pivot": 58.0, "stop": 55.0}, "header": {}, "bars": []}}}


def reply(monkeypatch, by_day=BY_DAY):
    monkeypatch.setattr(AB, "build_reply", lambda **k: copy.deepcopy(BOARD))
    return AB.timing_reply("SYN", now=NOW, load_day=loader(by_day), sessions=SESSIONS)


def test_timing_reply_passes_them_through_and_nothing_else_moves(monkeypatch):
    a = reply(monkeypatch)
    json.dumps(a, allow_nan=False)
    assert [c["tone"] for c in a[KEY]] == TONES and a["levels"]["pivot"] == 58.0 and a["levels"]["stop"] == 55.0
    monkeypatch.setattr(AB, "_timing_emas", lambda f: {})
    b = reply(monkeypatch)
    assert KEY not in b
    a.pop(KEY)
    assert json.dumps(a) == json.dumps(b)


def test_NEGATIVE_timing_no_bars_has_no_key_and_a_fault_still_serves_the_bars(monkeypatch):
    assert KEY not in reply(monkeypatch, by_day={})

    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(EO, "from_closes", boom)
    j = reply(monkeypatch)
    assert j["state"] == "ready" and j["bars"] and KEY not in j


# ═══════════════════════════════════════════ what running it loads ════════════════════════════════════════════════
def test_NEGATIVE_drawing_them_loads_no_broker_push_lane_alert_or_mongo_module():
    """The source guard reads import statements; this runs both paths in a clean interpreter."""
    code = ("import sys\nfrom datetime import date\n"
            "from types import SimpleNamespace as NS\n"
            "from sepa.antonacci import build as AB\nfrom sepa.short_term import charts as CH\n"
            "from tests import _sst_fixtures as FX\n"
            "days = FX.market_days(date(2025, 6, 2), date(2026, 12, 24))\n"
            "df = FX.synth(days, [100 + 0.3 * i for i in range(len(days))])\n"
            "a = AB._ema_curves('SYN', df, [{'d': d.isoformat()} for d in days])\n"
            "t = AB._timing_emas(NS(c=df['close'].tolist(), today=range(100, len(days))))\n"
            "s = CH._ema_overlay({}, df, 'D', [{'t': 1}] * 60, list(range(60)))\n"
            "from tests.test_antonacci_source_guard import banned_module\n"
            "bad = [m for m in sys.modules if banned_module(m)]\n"
            "ok = [len(a['ema_overlay']), len(t['ema_overlay']), len(s)] == [3, 3, 3]\n"
            "print(ok, bad); sys.exit(0 if ok and not bad else 1)\n")
    p = subprocess.run([sys.executable, "-c", code], cwd=str(Path(__file__).resolve().parents[1]),
                       capture_output=True, text=True, timeout=300)
    assert p.returncode == 0, p.stdout + p.stderr[-2000:]
