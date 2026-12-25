"""P5 (2026-12-25): the swing card's "Timing (5-min)" tab — his pick "Strategy frame + timing tab".

GET /sepa/antonacci/timing/{symbol}: one session of 5-minute bars from 04:00 ET, TIMING ONLY; the pivot, SST's
structural stop and the channel stop are COPIED from the daily card's chart of the same build. The 5-minute chart makes
no signal, no level and no stop. Same switch as the board (ANTONACCI_ON, False): off reads nothing. The minute read is
the Watch's own reader (chart_maps.gajjala.bars.frames_for + tile_payload, the Watch's 04:00 axis) with a loader that
never writes the cache. The world is WP-I's frozen fixture (tests/test_antonacci_build.py): one card, CART, pivot 58.34
/ SST stop 55.59. The 1-minute bars here are TEST INPUTS, not a level and not a threshold. NEGATIVE cases marked N.
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from daytrading import data as DD
from sepa.antonacci import build as AB
from sepa.antonacci import constants as K
from tests.test_antonacci_build import (  # noqa: F401 — fixtures, used by name
    AS_OF, NOW, entry, etf_metas, stock_metas, world,
)

ET = ZoneInfo("America/New_York")
PRIOR = date(2026, 12, 23)
SESSIONS = [AS_OF, PRIOR]                          # 12-24 (a half day) then the market day before it


def minutes(day: date, start=(3, 55), end=(12, 59), base=57.0):
    """1-minute bars in the minute loader's shape (naive UTC index, the loader's session tags). A test input."""
    t0 = datetime(day.year, day.month, day.day, *start, tzinfo=ET)
    t1 = datetime(day.year, day.month, day.day, *end, tzinfo=ET)
    idx, rows = [], []
    t, i = t0, 0
    while t <= t1:
        ts = pd.Timestamp(t).tz_convert("UTC").tz_localize(None)
        c = base + 0.01 * i
        idx.append(ts)
        rows.append({"open": c - 0.005, "high": c + 0.02, "low": c - 0.02, "close": c, "volume": 100.0 + i,
                     "session": DD._classify_session(ts)})
        t += timedelta(minutes=1)
        i += 1
    return pd.DataFrame(rows, index=pd.DatetimeIndex(idx))


def loader(by_day: dict, calls: list | None = None):
    """A load_day of the Watch's call shape over fixed frames, through the loader's own session filter."""
    def load(sym, day, force=False, include_premarket=True, include_afterhours=False):
        if calls is not None:
            calls.append((sym, day))
        df = by_day.get(day)
        if df is None:
            return None
        return DD._filter_sessions(df, include_premarket, include_afterhours)
    return load


def boom(*a, **k):
    raise AssertionError("read while it must not read")


@pytest.fixture()
def RD(entry, stock_metas, etf_metas):
    return lambda **kw: world(entry, stock_metas, etf_metas, **kw)


def timing(RD, sym="CART", by_day=None, calls=None, sessions=SESSIONS, **kw):
    by_day = {AS_OF: minutes(AS_OF), PRIOR: minutes(PRIOR, base=56.0)} if by_day is None else by_day
    return AB.timing_reply(sym, now=NOW, readers=RD(**kw), load_day=loader(by_day, calls), sessions=sessions)


# ═══════════════════════════════════════════════ the switch ══════════════════════════════════════════════════════
def test_N_off_returns_state_off_and_reads_nothing(monkeypatch):
    from sepa.antonacci import api as A
    assert K.ANTONACCI_ON is False
    monkeypatch.setattr(AB, "timing_reply", boom)
    monkeypatch.setattr(AB, "build_reply", boom)
    rd = AB.Readers(sst=boom, serve=boom, scan=boom, imap=boom, load=boom, splits=boom, market=boom)
    assert A.antonacci_timing_reply("CART", readers=rd, load_day=boom) == {"state": "off"}


def test_N_off_imports_no_build_and_no_minute_reader():
    code = ("import sys; from sepa.antonacci import api; r = api.antonacci_timing_reply('CART'); "
            "bad = [m for m in sys.modules if m in ('sepa.antonacci.build', 'chart_maps.gajjala.bars', "
            "'chart_maps.gajjala_watch.build', 'daytrading.data') or m.startswith('sepa.short_term')]; "
            "print(r, bad); sys.exit(0 if (r == {'state': 'off'} and not bad) else 1)")
    p = subprocess.run([sys.executable, "-c", code], cwd=str(Path(__file__).resolve().parents[1]),
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr


@pytest.fixture
def client():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from sepa.antonacci import api as A
    app = FastAPI()
    app.include_router(A.router)
    return TestClient(app)


HDR = {"X-User-Email": "reader@example.com"}


def test_route_off_on_and_signed_out(client, monkeypatch):
    monkeypatch.setattr(AB, "timing_reply", boom)
    assert client.get("/sepa/antonacci/timing/CART", headers=HDR).json() == {"state": "off"}
    assert client.get("/sepa/antonacci/timing/CART").status_code == 401
    seen = []
    monkeypatch.setattr(K, "ANTONACCI_ON", True)
    monkeypatch.setattr(AB, "timing_reply", lambda sym, **k: seen.append(sym) or {"state": "no_bars", "x": float("nan")})
    j = client.get("/sepa/antonacci/timing/cart", headers=HDR).json()
    assert seen == ["cart"] and j == {"state": "no_bars", "x": None}, "NaN never reaches a reply"
    monkeypatch.setattr(K, "ANTONACCI_ON", False)
    assert client.get("/sepa/antonacci/timing/CART", headers=HDR).json() == {"state": "off"}


# ═══════════════════════════════════════════════ switch on ═══════════════════════════════════════════════════════
def test_on_serves_5_minute_bars_from_4am_and_the_daily_levels_copied_exactly(RD, monkeypatch):
    from sepa.antonacci import api as A
    monkeypatch.setattr(K, "ANTONACCI_ON", True)
    board = AB.build_reply(now=NOW, readers=RD())
    daily = json.loads(json.dumps(board["charts"]["CART"]))
    calls = []
    j = A.antonacci_timing_reply("CART", now=NOW, readers=RD(), load_day=loader(
        {AS_OF: minutes(AS_OF), PRIOR: minutes(PRIOR, base=56.0)}, calls), sessions=SESSIONS)
    json.dumps(j, allow_nan=False)
    assert j["state"] == "ready" and j["frame"] == "5m" and j["session"] == AS_OF.isoformat()
    assert {c[0] for c in calls} == {"CART"}, "one symbol per request"
    # the levels: the daily card's, copied, never computed
    # pin updated 2026-12-25 (refix): the channel stop is the value the daily step line ENDS on (the last daily bar's
    # in-force `channel_stop`), not the header's next-session value; labelled "channel stop (display only)"
    assert j["levels"] == {**daily["levels"], "channel_stop": daily["bars"][-1]["channel_stop"],
                           "channel_stop_label": "channel stop (display only)",
                           "channel_status": daily["header"]["channel_status"],
                           "channel_stop_role": daily["header"]["channel_stop_role"]}
    assert j["levels"]["pivot"] == 58.34 and j["levels"]["stop"] == 55.59
    assert j["levels_source"] == AB.LEVELS_SOURCE == "copied from the daily (swing) frame"
    assert "no signal, no level and no stop" in j["words"]
    # the daily board is unchanged by the timing read
    assert json.loads(json.dumps(AB.build_reply(now=NOW, readers=RD())["charts"]["CART"])) == daily
    # 5-minute bars from 04:00 ET: the 03:55-03:59 prints are not pre-market and are not drawn
    stamps = [b["t"] for b in j["bars"]]
    assert stamps[0] == "2026-12-24 04:05" and stamps[-1] == "2026-12-24 13:00"
    assert len(stamps) == len(set(stamps)) == (13 * 60 - 4 * 60) // 5
    assert all(int(s[-2:]) % 5 == 0 for s in stamps)
    assert j["from_et"] == "04:00" and j["axis"]["from_et"] == "04:00" and j["frame_min"] == 5
    assert len(j["axis"]["x"]) == len(j["bars"]) and j["axis"]["x"][0] == 0
    assert j["bars"][0].get("s") == "pre" and "s" not in j["bars"][-1]
    # the 5-minute chart creates nothing: no curve, no marker, no level of its own
    assert not {"curves", "markers", "lines", "vol_avg", "signal"} & set(j)


def test_N_bars_far_from_the_pivot_never_move_a_level(RD):
    lo = timing(RD, by_day={AS_OF: minutes(AS_OF, base=10.0)})
    hi = timing(RD, by_day={AS_OF: minutes(AS_OF, base=900.0)})
    assert lo["state"] == hi["state"] == "ready"
    assert lo["levels"] == hi["levels"] == AB.timing_levels(AB.build_reply(now=NOW, readers=RD()), "CART")
    assert lo["bars"] != hi["bars"]


def test_falls_back_to_the_prior_session_when_the_live_one_has_no_bar(RD):
    j = timing(RD, by_day={PRIOR: minutes(PRIOR, start=(4, 0), end=(19, 59), base=56.0)})
    assert j["state"] == "ready" and j["session"] == PRIOR.isoformat() and j["tried"] == ["2026-12-24", "2026-12-23"]
    assert j["bars"][0]["t"] == "2026-12-23 04:05" and j["bars"][-1]["t"] == "2026-12-23 20:00"
    assert j["axis"]["to_et"] == "20:00", "after-hours printed: the axis runs to the extended close"


def test_N_no_bars_is_a_plain_message_never_an_empty_chart(RD):
    j = timing(RD, by_day={})
    assert j["state"] == "no_bars" and j["reason"] == "no_bars"
    # pin updated 2026-12-25 (refix): the text names the session the tab shows (the last tried, its fallback)
    assert j["text"] == AB.NO_BARS_TEXT.format(sym="CART", session="2026-12-23", tried="2026-12-24, 2026-12-23")
    assert j["session"] == "2026-12-23" and "cache holds no bars for CART on 2026-12-23" in j["text"]
    assert "bars" not in j and "axis" not in j
    assert j["levels"]["pivot"] == 58.34, "the daily levels are still named"


def test_N_a_failed_read_says_failed_not_no_bars(RD):
    j = AB.timing_reply("CART", now=NOW, readers=RD(), load_day=boom, sessions=SESSIONS)
    assert j["state"] == "no_bars" and j["reason"] == "failed"
    assert j["text"] == AB.FAILED_TEXT.format(sym="CART", tried="2026-12-24, 2026-12-23")


@pytest.mark.parametrize("sym", ["MOD", "XBI", "ZZZZ", ""])
def test_N_a_symbol_that_is_not_a_card_reads_no_bar(RD, sym):
    j = AB.timing_reply(sym, now=NOW, readers=RD(), load_day=boom, sessions=SESSIONS)
    assert j["state"] == "not_a_card" and "not a swing card" in j["text"] and "bars" not in j


def test_N_a_board_error_is_an_error_and_reads_no_bar(RD):
    j = AB.timing_reply("CART", now=NOW, readers=RD(scan=lambda: None), load_day=boom, sessions=SESSIONS)
    assert j["state"] == "error" and j["reason"] == "no SEPA scan on file"


def test_lower_case_symbol_is_the_card(RD):
    assert timing(RD, sym=" cart ")["state"] == "ready"


# ═══════════════════════════════════════════ the loader: no cache write ═════════════════════════════════════════
def test_minute_loader_live_day_fetches_one_day_and_a_past_day_reads_the_cache_only(monkeypatch):
    seen = []
    monkeypatch.setattr(DD, "_fetch_massive_minute", lambda s, a, b, *x, **k: seen.append(("fetch", s, a, b))
                        or minutes(AS_OF))
    monkeypatch.setattr(DD, "_mongo_get_day", lambda s, d: seen.append(("cache", s, d)) or minutes(PRIOR))
    monkeypatch.setattr(DD, "_mongo_put_day", boom)
    monkeypatch.setattr(DD, "load_intraday", boom)
    ld = AB._minute_loader(AS_OF)
    live = ld("CART", AS_OF, force=True, include_premarket=True, include_afterhours=True)
    past = ld("CART", PRIOR, force=True, include_premarket=True, include_afterhours=True)
    assert seen == [("fetch", "CART", AS_OF, AS_OF), ("cache", "CART", PRIOR)]
    assert "closed" not in set(live["session"]) and "closed" not in set(past["session"]), "nothing before 04:00 ET"
    assert len(live) == len(minutes(AS_OF)) - 5


def test_N_minute_loader_empty_is_none(monkeypatch):
    monkeypatch.setattr(DD, "_mongo_get_day", lambda s, d: None)
    monkeypatch.setattr(DD, "_fetch_massive_minute", lambda *a, **k: pd.DataFrame())
    ld = AB._minute_loader(AS_OF)
    assert ld("CART", PRIOR) is None and ld("CART", AS_OF) is None


def test_the_default_loader_through_frames_for_never_writes(RD, monkeypatch):
    monkeypatch.setattr(DD, "_fetch_massive_minute", lambda s, a, b, *x, **k: minutes(AS_OF))
    monkeypatch.setattr(DD, "_mongo_get_day", lambda s, d: minutes(PRIOR, base=56.0))
    monkeypatch.setattr(DD, "_mongo_put_day", boom)
    j = AB.timing_reply("CART", now=NOW, readers=RD(), sessions=SESSIONS)
    assert j["state"] == "ready" and j["session"] == AS_OF.isoformat()


@pytest.mark.parametrize("now,want", [
    (datetime(2026, 12, 24, 3, 59, tzinfo=ET), [date(2026, 12, 23)]),
    (datetime(2026, 12, 24, 4, 0, tzinfo=ET), [date(2026, 12, 24), date(2026, 12, 23)]),
    (datetime(2026, 12, 25, 10, 0, tzinfo=ET), [date(2026, 12, 24)]),
])
def test_timing_sessions_live_session_from_4am_then_the_prior_market_day(now, want):
    assert AB._timing_sessions(now) == want


# ═══════════════════════════════════════════════ the nits ════════════════════════════════════════════════════════
def test_the_channel_stop_legend_entry_names_the_line(RD):
    leg = AB.build_reply(now=NOW, readers=RD())["charts"]["CART"]["legend"]["channel_stop"]
    assert leg.startswith("channel stop (display only)") and AB.CHANNEL_STOP_LEGEND_NAME == "channel stop (display only)"
    assert "NOT the trade stop" in leg and "channel, display only" in leg


# ═══════════════════════════════════ refix 2026-12-25: the source guard's axis ════════════════════════════════════
def _bars_5m(day: date, last=(15, 55), start=(4, 5)):
    """5-minute bar stamps in the served shape (stamped at the bar's close). A test input."""
    t = datetime(day.year, day.month, day.day, *start)
    end = datetime(day.year, day.month, day.day, *last)
    out = []
    while t <= end:
        out.append({"t": t.strftime("%Y-%m-%d %H:%M")})
        t += timedelta(minutes=5)
    return out


@pytest.mark.parametrize("session,last", [
    ("2026-12-22", (15, 55)),            # a full day, regular hours only
    ("2026-12-22", (19, 55)),            # a full day with after-hours prints: the axis runs to 20:00
    ("2026-12-24", (12, 55)),            # a half day (13:00 close)
    ("2026-12-24", (16, 30)),            # a half day with after-hours prints: the half day's extended close
    (date(2026, 12, 23), (9, 0)),        # a date object, pre-market only
])
def test_the_timing_axis_is_the_watch_axis_exactly(session, last):
    from chart_maps.gajjala_watch import build as WB
    bars = _bars_5m(date.fromisoformat(str(session)[:10]), last=last)
    end = AB.timing_axis_end(session, bars)
    assert end == WB.axis_end(session, bars)
    assert AB.timing_frame_min("5m") == WB._frame_min("5m") == 5
    assert AB.timing_axis(session, 5, bars, end) == WB.axis(session, 5, bars, end)


def test_the_half_day_extended_close_is_the_alert_module_s_value():
    from chart_maps.gajjala import alerts as AL
    from datetime import time as dtime
    assert dtime(*AB.HALF_DAY_EXT_CLOSE) == AL.HALF_DAY_AH_CLOSE


def test_N_the_axis_helper_never_reads_a_banned_module():
    """The package's source guard, narrowed to the timing path: running the timing read loads no broker, push, lane
    or alert module (a clean interpreter)."""
    code = ("import sys, re\n"
            "from sepa.antonacci import build as AB\n"
            "AB.timing_axis('2026-12-24', 5, [{'t': '2026-12-24 16:30'}], AB.timing_axis_end('2026-12-24', "
            "[{'t': '2026-12-24 16:30'}]))\n"
            "from chart_maps.gajjala import bars\n"
            "from tests.test_antonacci_source_guard import banned_module\n"
            "bad = [m for m in sys.modules if banned_module(m)]\n"
            "print(bad); sys.exit(1 if bad else 0)\n")
    p = subprocess.run([sys.executable, "-c", code], cwd=str(Path(__file__).resolve().parents[1]),
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr


# ═══════════════════════════ refix 2026-12-25: the violet line = the daily step's last value ═══════════════════════
def _board_with(board, **last):
    import copy
    b = copy.deepcopy(board)
    b["charts"]["CART"]["bars"][-1].update(last)
    return b


def test_the_timing_channel_stop_is_the_value_the_daily_step_line_ends_on(RD):
    board = AB.build_reply(now=NOW, readers=RD())
    ch = board["charts"]["CART"]
    assert ch["bars"][-1]["in_trend"] is True
    assert AB.timing_levels(board, "CART")["channel_stop"] == ch["bars"][-1]["channel_stop"]
    # the header's stop_next_session = max(stop, lower[T]) may sit above the step's last value max(stop, lower[T-1]):
    # the timing line follows the daily chart's step, never the header
    b = copy_header(board, channel_stop=ch["bars"][-1]["channel_stop"] + 1.25)
    lv = AB.timing_levels(b, "CART")
    assert lv["channel_stop"] == ch["bars"][-1]["channel_stop"] != b["charts"]["CART"]["header"]["channel_stop"]
    assert lv["channel_stop_label"] == AB.CHANNEL_STOP_LEGEND_NAME == "channel stop (display only)"
    b2 = _board_with(board, channel_stop=55.75)
    assert AB.timing_levels(b2, "CART")["channel_stop"] == 55.75


def copy_header(board, **h):
    import copy
    b = copy.deepcopy(board)
    b["charts"]["CART"]["header"].update(h)
    return b


@pytest.mark.parametrize("last", [
    {"in_trend": False, "channel_stop": 56.0},     # out of trend: the daily chart draws no step on that bar
    {"in_trend": True, "channel_stop": None},      # the entry bar: in trend, no stop in force yet
    {"in_trend": None, "channel_stop": 56.0},      # not served as true
])
def test_N_no_in_force_step_on_the_last_daily_bar_draws_no_timing_channel_stop(RD, last):
    board = _board_with(AB.build_reply(now=NOW, readers=RD()), **last)
    assert AB.timing_levels(board, "CART")["channel_stop"] is None


def test_N_daily_channel_stop_in_force_of_nothing_is_none():
    assert AB.daily_channel_stop_in_force(None) is None
    assert AB.daily_channel_stop_in_force({"bars": []}) is None
    assert AB.daily_channel_stop_in_force({"bars": [{"in_trend": True, "channel_stop": float("nan")}]}) is None


# ══════════════════════════════ refix 2026-12-25: no bars names the session; no past fetch ═══════════════════════
def test_N_a_holiday_reads_the_prior_session_from_the_cache_only_and_names_it(RD, monkeypatch):
    holiday = datetime(2026, 12, 25, 10, 0, tzinfo=ET)
    cached = []
    monkeypatch.setattr(DD, "_fetch_massive_minute", boom)
    monkeypatch.setattr(DD, "_mongo_get_day", lambda s, d: cached.append(d) or None)
    monkeypatch.setattr(DD, "_mongo_put_day", boom)
    monkeypatch.setattr(DD, "load_intraday", boom)
    j = AB.timing_reply("CART", now=holiday, readers=RD())
    assert j["state"] == "no_bars" and j["reason"] == "no_bars" and j["session"] == "2026-12-24"
    assert j["text"] == ("The 5-minute cache holds no bars for CART on 2026-12-24 (for example a holiday, or before "
                         "04:00 ET). Sessions tried: 2026-12-24. No timing chart.")
    assert set(cached) <= {date(2026, 12, 24), date(2026, 12, 23)} and date(2026, 12, 24) in cached
    assert "bars" not in j and "axis" not in j


def test_N_before_4am_names_the_prior_session_and_fetches_nothing(RD, monkeypatch):
    # fixture updated 2026-12-25: Monday 12-28, whose last session IS the world's 12-24. At 12-24 03:30 the world's SST
    # entry (session 12-24) would come from a session that had not happened, and the build now refuses such a list.
    early = datetime(2026, 12, 28, 3, 30, tzinfo=ET)
    monkeypatch.setattr(DD, "_fetch_massive_minute", boom)
    monkeypatch.setattr(DD, "_mongo_get_day", lambda s, d: None)
    monkeypatch.setattr(DD, "_mongo_put_day", boom)
    j = AB.timing_reply("CART", now=early, readers=RD())
    assert j["state"] == "no_bars" and j["session"] == "2026-12-24" and "on 2026-12-24" in j["text"]


# ════════════════════════════ refix 2026-12-25: the caller's industry filter rides through ═══════════════════════
def test_timing_rebuilds_the_board_with_the_caller_s_industry_filter(RD, monkeypatch):
    seen = []
    real = AB.build_reply

    def spy(**k):
        seen.append(k.get("industry_filter"))
        return real(**k)
    monkeypatch.setattr(AB, "build_reply", spy)
    on = AB.timing_reply(
        "CART", now=NOW, readers=RD(), load_day=loader({AS_OF: minutes(AS_OF)}), sessions=SESSIONS,
        industry_filter=True)
    off = AB.timing_reply("CART", now=NOW, readers=RD(), load_day=loader({AS_OF: minutes(AS_OF)}), sessions=SESSIONS)
    assert seen == [True, False]
    assert on["state"] == off["state"] == "ready" and on["industry_filter"] is True and off["industry_filter"] is False
    assert on["levels"] == AB.timing_levels(real(now=NOW, readers=RD(), industry_filter=True), "CART")


def test_N_a_card_only_on_the_filtered_board_is_found_only_with_the_filter(RD, monkeypatch):
    """A board whose card set depends on the filter (the fake below): with the caller's filter the card finds its
    timing; without it, it is not a card and reads no bar."""
    real = AB.build_reply

    def fake(**k):
        b = real(**{**k, "industry_filter": False})
        if not k.get("industry_filter"):
            b = {**b, "cards": [c for c in b["cards"] if c["symbol"] != "CART"]}
        return b
    monkeypatch.setattr(AB, "build_reply", fake)
    got = AB.timing_reply("CART", now=NOW, readers=RD(), load_day=loader({AS_OF: minutes(AS_OF)}), sessions=SESSIONS,
                          industry_filter=True)
    assert got["state"] == "ready"
    miss = AB.timing_reply("CART", now=NOW, readers=RD(), load_day=boom, sessions=SESSIONS)
    assert miss["state"] == "not_a_card" and "bars" not in miss


def test_the_route_carries_industry_filter(client, monkeypatch):
    seen = []
    monkeypatch.setattr(K, "ANTONACCI_ON", True)
    monkeypatch.setattr(AB, "timing_reply", lambda sym, **k: seen.append(k.get("industry_filter")) or {"state": "x"})
    client.get("/sepa/antonacci/timing/CART?industry_filter=true", headers=HDR)
    client.get("/sepa/antonacci/timing/CART", headers=HDR)
    assert seen == [True, False]
