"""EMA 9 / 21 / 50 on the 🧭 index strip, the backend half (`supply_demand/index_ema.py`, spec addendum §4 V, 2026-12-28).

What must hold: the curves are the shared overlay math on a stored history that is PROVED to be the chart's own bars, cut
to the strip's `as_of`; the weekly read is completed weeks only; a live print is never a bar and is compared only when it
is newer than the close, stamped and on the same price basis; one store read per serve, no fetch, no write.
"""
from __future__ import annotations

import ast
import copy
import json
import socket
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import chart_maps.drop10_tab as D10                     # noqa: E402
import supply_demand.demand_reentry                     # noqa: E402,F401  (real module before any fixture stubs it)
from chart_maps import board as B                       # noqa: E402
from chart_maps import ema_overlay as EO                # noqa: E402
from rotation import tracker as RT                      # noqa: E402
from sepa import prices as P                            # noqa: E402
from supply_demand import index_ema as IE               # noqa: E402
from supply_demand import index_zones as IZ             # noqa: E402
from tests.test_index_zones_2026_09_16 import FakeColl  # noqa: E402

SRC = Path(IE.__file__)
THU24 = "2026-12-24"                                    # Fri 2026-12-25 is a holiday
MON28 = date(2026, 12, 28)


class Refused(BaseException):
    """BaseException on purpose: no `except Exception` in the code under test can hide it."""


def _refuse(*a, **k):
    raise Refused("the strip may not reach the network or a fetching reader")


@pytest.fixture(autouse=True)
def _sealed(monkeypatch):
    monkeypatch.setattr(socket.socket, "connect", _refuse)
    monkeypatch.setattr(socket, "create_connection", _refuse)
    for name in ("load_prices", "closed_daily_frame", "bulk_snapshot", "bulk_live_prices"):
        monkeypatch.setattr(P, name, _refuse)


# ── helpers ──────────────────────────────────────────────────────────────────────────────────────────────────────
def frame(closes, end=THU24, hour=5):
    idx = pd.bdate_range(end=end, periods=len(closes)) + pd.Timedelta(hours=hour)
    c = [float(x) for x in closes]
    return pd.DataFrame({"open": c, "high": [x + 1 for x in c], "low": [x - 1 for x in c], "close": c, "volume": 1e6},
                        index=idx)


def wave(n):
    return [round(100 + i * 0.2 + (i % 7) * 0.9 - (i % 11) * 0.6, 2) for i in range(n)]


def entry(df, drawn=60, *, as_of=None, sym="QQQ", live_px=None):
    bars = B._frame_to_bars(df.tail(drawn))
    return {"symbol": sym, "available": True, "as_of": as_of or bars[-1]["t"], "close": bars[-1]["c"], "bars": bars,
            "live_px": live_px}


def ns(y, m, d, hh, mm=0):
    """A Massive lastTrade.t stamp for a UTC wall clock (nanoseconds)."""
    return int(datetime(y, m, d, hh, mm, tzinfo=timezone.utc).timestamp()) * 10 ** 9


def row(px, ts, prev=None):
    return {"price": px, "last_trade_price": px, "last_trade_ts_ms": ts, "prev_day_close": prev}


def with_ema(e, df, r=None, session=MON28):
    return IE.with_ema(e, df, r, session=session)


def tones(out):
    return {c["tone"]: c["values"] for c in out.get(EO.KEY) or []}


# ── 1. the daily curves ──────────────────────────────────────────────────────────────────────────────────────────
def test_overlay_is_the_shared_math_on_the_cut_history():
    df = frame(wave(300))
    out = with_ema(entry(df), df)
    want = {"symbol": "QQQ", "bars": entry(df)["bars"]}
    EO.attach(want, df)
    assert out[EO.KEY] == want[EO.KEY] and list(tones(out)) == ["ema9", "ema21", "ema50"]
    read = out[IE.READ_KEY]
    assert tuple(read) == IE.READ_KEYS
    assert read["basis"] == "stored_history" and read["reason"] is None and read["history_bars"] == 300


@pytest.mark.parametrize("before,first", [(49, True), (48, False)])
def test_the_first_drawn_bar_has_a_50_only_with_49_bars_before_it(before, first):
    df = frame(wave(before + 60))
    assert (tones(with_ema(entry(df, 60), df))["ema50"][0] is not None) is first


def test_a_stored_bar_after_as_of_changes_nothing():
    """SPY's case on 2026-12-28: the store already held the running session."""
    df = frame(wave(200))
    later = pd.concat([df, frame([999.0], end="2026-12-28", hour=2)])
    assert with_ema(entry(df), later) == with_ema(entry(df), df)


def test_the_stored_day_is_the_date_part_whatever_the_hour():
    a, b = frame(wave(120), hour=5), frame(wave(120), hour=2)
    assert with_ema(entry(a), a) == with_ema(entry(a), b)


@pytest.mark.parametrize("off,ok", [(0.004, True), (0.01, False)])
def test_one_close_off_by_a_cent_is_not_the_same_history(off, ok):
    df = frame(wave(120))
    e = entry(df)
    moved = df.copy()
    moved.iloc[-30, moved.columns.get_loc("close")] += off
    out = with_ema(e, moved)
    assert (EO.KEY in out) is ok
    assert out[IE.READ_KEY]["reason"] == (None if ok else "stored history does not match the chart's bars")


def _served_only(out, reason):
    read = out[IE.READ_KEY]
    assert EO.KEY not in out
    assert (read["basis"], read["reason"], read["weekly"], read["weekly_reason"]) == ("served_bars", reason, None, reason)


def test_NEGATIVE_an_unproved_history_serves_no_curve_and_says_why():
    df = frame(wave(120))
    e = entry(df)
    _served_only(with_ema(e, None), "no stored price history for QQQ")
    _served_only(with_ema(e, df[df.index > "2027-01-01"]), "no stored price history for QQQ")
    _served_only(with_ema(e, df[df.index < "2026-12-24"]), "stored history stops at 2026-12-23")
    mismatch = "stored history does not match the chart's bars"
    _served_only(with_ema(e, df.drop(df.index[-20])), mismatch)
    assert with_ema(e, df.drop(df.index[-20]))[IE.READ_KEY]["history_bars"] == len(e["bars"])
    # a day only the STORE has would move every later value too
    e2 = {**e, "bars": e["bars"][:10] + e["bars"][11:]}
    _served_only(with_ema(e2, df), mismatch)
    _served_only(with_ema({**e, "bars": []}, df), mismatch)


# ── 2. weekly ────────────────────────────────────────────────────────────────────────────────────────────────────
def weeks_frame(n, end="2026-12-18"):
    """`n` full weeks; week w (1…n) closes at w on its Friday."""
    fri = [pd.Timestamp(end) - timedelta(weeks=n - 1 - i) for i in range(n)]
    rows = {f - timedelta(days=4 - k) + timedelta(hours=5): (w + 1 if k == 4 else 500.0)
            for w, f in enumerate(fri) for k in range(5)}
    c = pd.Series(rows)
    return pd.DataFrame({"open": c, "high": c, "low": c, "close": c, "volume": 1.0})


def test_weekly_by_hand_on_1_to_60():
    got, why = IE.weekly_read(weeks_frame(60))
    assert why is None and got["weeks"] == 60 and got["week_end"] == "2026-12-18"
    assert IE.WEEK_TAIL == RT.WINDOW_FAST + 1 == 6
    assert got["closes"] == [55, 56, 57, 58, 59, 60] and len(got["dates"]) == 6
    assert [c["tone"] for c in got["curves"]] == ["ema9", "ema21", "ema50"]
    for c, p in zip(got["curves"], (9, 21, 50)):
        r = (p - 1) / (p + 1)
        assert c["values"] == pytest.approx([t - (p - 1) / 2 * (1 - r ** (t - 1)) for t in range(55, 61)], abs=0.0051)


@pytest.mark.parametrize("n,want", [(49, ["ema9", "ema21"]), (50, ["ema9", "ema21", "ema50"]), (8, [])])
def test_NEGATIVE_too_few_weeks_is_an_absent_tone(n, want):
    got, _ = IE.weekly_read(weeks_frame(n))
    assert [c["tone"] for c in got["curves"]] == want and got["weeks"] == n


def test_a_thursday_completes_its_week_only_when_friday_was_closed():
    df = frame(wave(60), end=THU24)
    got, _ = IE.weekly_read(df)
    assert got["week_end"] == THU24 and got["dates"][-1] == THU24 and got["closes"][-1] == df["close"].iloc[-1]
    normal = frame(wave(60), end="2026-12-17")
    assert IE.weekly_read(normal)[0]["week_end"] == "2026-12-11"


def test_NEGATIVE_a_saturday_read_still_missing_friday_drops_that_week():
    """Only the history decides: a week lacking its Friday is not complete because the calendar moved on."""
    df = frame(wave(60), end="2026-12-17")
    out = IE.with_ema(entry(df), df, None, session=date(2026, 12, 19))
    assert out[IE.READ_KEY]["weekly"]["week_end"] == "2026-12-11"


def test_NEGATIVE_no_completed_week_at_all():
    df = frame([1, 2, 3], end="2026-12-16")
    assert IE.completed_weeks(df) is None and IE.weekly_read(df) == (None, IE.NO_WEEK)


# ── 3. the quote ─────────────────────────────────────────────────────────────────────────────────────────────────
AFTER = ns(2026, 12, 29, 0, 10)                         # Mon 2026-12-28 19:10 ET


def quote(live_px, r, *, as_of=THU24, close=512.40, session=MON28):
    return IE.quote_read({"live_px": live_px, "as_of": as_of, "close": close}, r, session=session)


def test_a_newer_stamped_quote_carries_its_own_date_and_time():
    want = {"state": "ok", "px": 510.7, "date": "2026-12-28", "time_et": "19:10", "session": "afterhours",
            "is_today": True}
    assert quote(510.7, row(510.70, AFTER, 512.40)) == want
    assert quote(510.7, row(510.70, AFTER // 10 ** 6, 512.40)) == want, "millisecond stamps read the same"
    assert quote(510.7, row(510.70, AFTER, 512.40), session=date(2026, 12, 29))["is_today"] is False


@pytest.mark.parametrize("live_px,r,state", [
    (None, row(510.7, AFTER), "no_quote"),
    (510.7, None, "undated"),
    (510.7, row(510.7, None), "undated"),
    (510.7, {"price": 510.7, "last_trade_ts_ms": AFTER}, "undated"),                    # it came off the day bar
    (510.7, row(509.1, AFTER), "undated"),                                              # not the print shown
    (512.5, row(512.5, ns(2026, 12, 24, 22), 512.40), "same_session"),
    (102.1, row(102.1, AFTER, 102.48), "basis"),                                        # 5-for-1
])
def test_NEGATIVE_a_quote_that_may_not_be_compared_says_why_and_carries_no_price(live_px, r, state):
    assert quote(live_px, r) == {"state": state}
    assert state in IE.QUOTE_STATES


def test_NEGATIVE_fridays_trade_is_never_set_against_fridays_close():
    fri = row(700.0, ns(2026, 12, 18, 23, 30), 690.0)
    for session in (date(2026, 12, 19), date(2026, 12, 21)):
        assert quote(700.0, fri, as_of="2026-12-18", session=session) == {"state": "same_session"}


def test_the_basis_guard_is_the_existing_tolerance_and_reads_the_next_session_only(monkeypatch):
    near = row(510.7, AFTER, 512.40 * (1 + D10.PREV_CLOSE_TOL_PCT / 200))
    assert quote(510.7, near)["state"] == "ok"
    monkeypatch.setattr(D10, "PREV_CLOSE_TOL_PCT", D10.PREV_CLOSE_TOL_PCT / 10)
    assert quote(510.7, near)["state"] == "basis"
    # two sessions after the close the snapshot's prior close is another day's: not comparable, so not a mismatch
    assert quote(650.0, row(650.0, ns(2026, 12, 29, 20), 655.0))["state"] == "ok"


# ── 4. served(): one read, additive, never a write ───────────────────────────────────────────────────────────────
def _doc(df):
    e = {k: v for k, v in entry(df).items() if k != "live_px"}
    return {"_id": "2026-12-28", "date": "2026-12-28",
            "indexes": {s: {**copy.deepcopy(e), "symbol": s} for s in ("SPY", "QQQ")}}


def test_served_reads_the_history_once_and_only_adds_two_keys(monkeypatch):
    df = frame(wave(300))
    calls = []
    monkeypatch.setattr(P, "bulk_cached_frames", lambda syms: calls.append(list(syms)) or {"SPY": df, "QQQ": df})
    coll = FakeColl({"2026-12-28": _doc(df)})
    before = copy.deepcopy(coll.docs)
    rows = {"SPY": row(130.0, AFTER)}
    got = IZ.served(live={"SPY": 130.0}, rows=rows, coll=coll, today=MON28)
    assert calls == [["SPY", "QQQ"]] and coll.writes == 0 and coll.docs == before
    monkeypatch.setattr(IE, "with_ema", lambda e, *a, **k: e)
    was = IZ.served(live={"SPY": 130.0}, rows=rows, coll=coll, today=MON28)
    assert {k: v for k, v in got.items() if k != "indexes"} == {k: v for k, v in was.items() if k != "indexes"}
    for sym, old in was["indexes"].items():
        new = got["indexes"][sym]
        assert set(new) - set(old) == {EO.KEY, IE.READ_KEY}
        assert {k: new[k] for k in old} == old
    json.dumps(got, allow_nan=False)


def test_NEGATIVE_a_raising_reader_serves_the_strip_as_before(monkeypatch):
    df = frame(wave(100))
    calls = []

    def boom(syms):
        calls.append(syms)
        raise RuntimeError("mongo down")
    monkeypatch.setattr(P, "bulk_cached_frames", boom)
    got = IZ.served(live={}, rows={}, coll=FakeColl({"2026-12-28": _doc(df)}), today=MON28)
    assert len(calls) == 1
    for sym, e in got["indexes"].items():
        _served_only(e, f"no stored price history for {sym}")
        assert e["bars"] and IZ.PROGRESS_KEY in e


def test_NEGATIVE_a_cold_store_reads_no_history(monkeypatch):
    monkeypatch.setattr(P, "bulk_cached_frames", _refuse)
    assert IZ.served(live={}, rows={}, coll=FakeColl(), today=MON28)["indexes"] == {}


def test_with_ema_never_mutates_and_never_raises(monkeypatch):
    df = frame(wave(120))
    e, r = entry(df, live_px=120.0), row(120.0, AFTER)
    snap, frame_snap = copy.deepcopy((e, r)), df.copy()
    with_ema(e, df, r)
    assert (e, r) == snap and df.equals(frame_snap)
    assert with_ema("junk", df) == "junk"
    monkeypatch.setattr(IE, "cut", lambda *a: 1 / 0)
    monkeypatch.setattr(IE, "quote_read", lambda *a, **k: 1 / 0)
    out = with_ema(e, df, r)
    _served_only(out, IE.UNREAD)
    assert out[IE.READ_KEY]["quote"] == {"state": "undated"}


def test_NEGATIVE_warm_stores_neither_key(monkeypatch):
    df = frame([100 + (i % 40) * 0.5 for i in range(300)])
    coll = FakeColl()
    IZ.warm(coll=coll, store_docs={}, loader=lambda s: df, today=MON28, namer=lambda s: s)
    stored = coll.docs["2026-12-28"]["indexes"]
    assert stored and all(EO.KEY not in e and IE.READ_KEY not in e for e in stored.values())


def test_NEGATIVE_the_module_names_no_fetching_reader_and_no_write():
    tree = ast.parse(SRC.read_text())
    names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} | \
            {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | \
            {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
    assert "bulk_cached_frames" in names
    assert not names & {"load_prices", "closed_daily_frame", "bulk_snapshot", "bulk_live_prices", "replace_one",
                        "update_one", "insert_one", "ewm"}


# ── 5. a made-up history, checked against a loop written here ────────────────────────────────────────────────────
MADE_UP_END = "2033-03-18"                              # a Friday: 500 weekdays are exactly 100 full weeks


def made_up_closes():
    """500 invented closes: a slow climb, a triangle wave and a small repeating step, in whole cents. No market data.
    `IndexEmaPanel.test.tsx` builds the same series by the same formula and pins the same daily numbers."""
    return [(20000 + 20 * i + 120 * abs((i + 55) % 120 - 60) + (i * 37 % 11 - 5) * 20) / 100 for i in range(500)]


def by_loop(closes, period):
    """The EMA by its own recurrence, seeded on the first close; every value, nothing shared with the code under test."""
    a, out = 2 / (period + 1), [closes[0]]
    for c in closes[1:]:
        out.append(a * c + (1 - a) * out[-1])
    return out


def test_known_answer_on_a_made_up_history():
    c = made_up_closes()
    df = frame(c, end=MADE_UP_END)
    out = IE.with_ema(entry(df, 252, sym="SYN"), df, None, session=date(2033, 3, 21))
    read, week = out[IE.READ_KEY], out[IE.READ_KEY]["weekly"]
    fridays = c[4::5]
    assert (len(c), c[-1], len(fridays)) == (500, 316.60, 100)
    # the loop's own answers, to the cent
    daily = {p: by_loop(c, p)[-1] for p in (9, 21, 50)}
    weekly = {p: by_loop(fridays, p)[-1] for p in (9, 21, 50)}
    assert {p: round(v, 2) for p, v in daily.items()} == {9: 311.31, 21: 308.85, 50: 313.07}
    assert {p: round(v, 2) for p, v in weekly.items()} == {9: 312.79, 21: 316.36, 50: 307.33}
    assert round((daily[50] - daily[21]) / c[-1] * 100, 2) == 1.33
    # the code under test: the number to print, and the drawn line's end
    assert {x["tone"]: x["last"] for x in out[EO.KEY]} == {f"ema{p}": round(v, 6) for p, v in daily.items()}
    assert {t: v[-1] for t, v in tones(out).items()} == {"ema9": 311.31, "ema21": 308.85, "ema50": 313.07}
    assert all(len(v) == 252 and v[0] is not None for v in tones(out).values()), "warm at the first drawn bar"
    assert (read["basis"], read["reason"], read["history_bars"]) == ("stored_history", None, 500)
    assert (week["week_end"], week["weeks"], week["closes"]) == (MADE_UP_END, 100, fridays[-6:])
    assert {x["tone"]: x["last"] for x in week["curves"]} == {f"ema{p}": round(v, 6) for p, v in weekly.items()}


def test_NEGATIVE_the_made_up_answer_is_the_first_close_seed_over_every_bar():
    """Started at the first DRAWN bar the 50 is another number, so the known answer proves the whole history was read."""
    c = made_up_closes()
    assert abs(by_loop(c[-60:], 50)[-1] - by_loop(c, 50)[-1]) > 0.05
