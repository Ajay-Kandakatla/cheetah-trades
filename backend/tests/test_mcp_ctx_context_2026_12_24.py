"""🔌 WP-4 `context` (SPEC v2 mcp-ctx 2026-12-24 §2.3–§2.5, §2.0 rule 6): mcp_rs.bars_ro, entry_context,
ticker_context, breakouts.

Every reader runs over the house fakes (tests/_mcp_rs_fakes.FakeDb) behind the REAL read-only wrapper
(mcp_rs.db.ReadDb); `sepa.prices._mongo_coll` is the wrapper's `price_cache` handle, exactly as
db.install_process_guards presets it. `load_prices`, `closed_daily_frame` and `history_for_symbol` raise in every
test (they can fetch), except the one equality test that runs the UI function on the same frame.
"""
from __future__ import annotations

import copy
import random
import sys
import types
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from mcp_rs import bars_ro as BR
from mcp_rs import breakouts as BK
from mcp_rs import db as D
from mcp_rs import entry_context as EC
from mcp_rs import envelope as E
from mcp_rs import paging as PG
from mcp_rs import ticker_context as TC
from mcp_rs import tools as T
from sepa import prices
from sepa import breakout as _BREAKOUT
from tests._mcp_rs_fakes import FakeDb

REAL_HISTORY = _BREAKOUT.history_for_symbol

ET = ZoneInfo("America/New_York")


# ── fixtures ──────────────────────────────────────────────────────────────────────────────────────────────────────
def et(y, mo, d, h=0, mi=0, s=0) -> datetime:
    return datetime(y, mo, d, h, mi, s, tzinfo=ET)


def ep(*a) -> float:
    return et(*a).timestamp()


def bars(last_day: date, n: int, *, seed=1, base=10.0, vol=2e6, drift=0.002, spikes=(), stamp_hour=2) -> list:
    """`n` weekday bars ending `last_day`, stored the house way (naive datetime at 02:00). `spikes` = offsets from
    the end whose bar is a +6% day on 4x volume (a breakout bar)."""
    rng = random.Random(seed)
    days = pd.bdate_range(end=pd.Timestamp(last_day), periods=n)
    out, px = [], base
    for i, d in enumerate(days):
        o = px
        if (n - 1 - i) in spikes:
            c, v = px * 1.06, vol * 4
        else:
            c, v = px * (1 + drift + rng.uniform(-0.015, 0.015)), vol * (0.8 + 0.4 * rng.random())
        out.append({"date": datetime(d.year, d.month, d.day, stamp_hour), "open": round(o, 4),
                    "high": round(max(o, c) * 1.004, 4), "low": round(min(o, c) * 0.996, 4), "close": round(c, 4),
                    "volume": round(v, 1)})
        px = c
    return out


def price_doc(sym, bars_list, cached_at) -> dict:
    return {"_id": f"pc:{sym}", "symbol": sym, "cached_at": cached_at, "bars": bars_list}


class World:
    """One fake database behind the real ReadDb; `prices._mongo_coll` = its price_cache handle."""

    def __init__(self, monkeypatch):
        self.db = FakeDb()
        self.rdb = D.ReadDb(self.db)
        self.log = D.ReadLog()
        self.rdb.bind(self.log)
        monkeypatch.setattr(prices, "_mongo_coll", self.rdb["price_cache"])
        monkeypatch.setattr(prices, "_mongo_disabled", False)

    def put(self, coll, *docs):
        c = self.db[coll]
        for d in docs:
            c.docs[d["_id"]] = copy.deepcopy(d)

    def price(self, sym, bars_list, cached_at):
        self.put("price_cache", price_doc(sym, bars_list, cached_at))

    def clean(self):
        assert self.db.write_calls() == []
        assert self.log.refused == [] and self.log.stray == []


@pytest.fixture(autouse=True)
def no_fetch(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("a fetching path was called")
    from sepa import breakout
    monkeypatch.setattr(prices, "load_prices", boom)
    monkeypatch.setattr(prices, "closed_daily_frame", boom, raising=False)
    monkeypatch.setattr(breakout, "history_for_symbol", boom)
    yield


@pytest.fixture
def w(monkeypatch):
    return World(monkeypatch)


@pytest.fixture
def no_events(monkeypatch):
    """A stand-in for mcp_rs.events (WP-3) that serves the frozen data shape."""
    import mcp_rs
    calls = []

    def read(rdb, now, args):
        calls.append(dict(args))
        return {"status": "ok", "data": {"events": [], "page": {"has_more": False, "next_cursor": "c"}}}
    fake = types.SimpleNamespace(read=read, calls=calls)
    monkeypatch.setitem(sys.modules, "mcp_rs.events", fake)
    monkeypatch.setattr(mcp_rs, "events", fake, raising=False)
    return fake


def frame_of(bars_list) -> pd.DataFrame:
    df = pd.DataFrame(bars_list)
    df["date"] = pd.to_datetime(df["date"])
    return df.set_index("date")[["open", "high", "low", "close", "volume"]]


# ── bars_ro: the closed-bar rule (§2.0 rule 6) ────────────────────────────────────────────────────────────────────
def test_todays_bar_is_never_closed_during_the_session():
    f = frame_of(bars(date(2026, 12, 22), 30))
    sp = BR.closed_split(f, ep(2026, 12, 22, 12, 21))
    assert sp["partial"]["date"] == "2026-12-22" and sp["partial"]["partial"] is True
    assert BR.last_day(sp["closed"]) == date(2026, 12, 21)
    assert sp["closed_basis"] == BR.BASIS_NOT_PROVABLE and sp["reason"] == BR.NOT_PROVABLE_REASON


def test_yesterdays_bar_cached_midday_that_day_is_never_closed():
    """C1: the doc's last bar is an EARLIER day's, written at 12:21 on that day → partial, never the last closed."""
    f = frame_of(bars(date(2026, 12, 22), 30))
    sp = BR.closed_split(f, ep(2026, 12, 22, 12, 21))           # read on 12-24: the doc never got a later write
    assert sp["partial"]["date"] == "2026-12-22"
    assert BR.last_closed_bar(sp)["date"] == "2026-12-21"
    assert BR.last_closed_bar(sp)["closed_basis"] == "not_provable"


def test_half_day_bar_cached_after_1300_is_closed_and_the_settle_counts():
    f = frame_of(bars(date(2026, 12, 24), 30))
    ok = BR.closed_split(f, ep(2026, 12, 24, 13, 1))
    assert ok["partial"] is None and ok["closed_basis"] == BR.BASIS_AFTER_CLOSE
    assert BR.last_day(ok["closed"]) == date(2026, 12, 24)
    early = BR.closed_split(f, ep(2026, 12, 24, 13, 0, 10))     # inside the 30 s settle
    assert early["partial"] is not None


def test_regular_day_needs_1600_plus_settle():
    from chart_maps.luk import constants as LC
    f = frame_of(bars(date(2026, 12, 22), 30))
    edge = ep(2026, 12, 22, 16, 0) + LC.LUK_DAILY_TRUST_AFTER_SEC
    assert BR.closed_split(f, edge)["partial"] is None
    assert BR.closed_split(f, edge - 1)["partial"] is not None
    assert BR.closed_split(f, ep(2026, 12, 22, 13, 1))["partial"] is not None    # 13:00 is NOT a close on a full day


def test_cached_at_zero_or_missing_is_bad_history():
    f = frame_of(bars(date(2026, 12, 22), 30))
    for c in (0, None, -5, float("nan"), True):
        sp = BR.closed_split(f, c)
        assert sp["closed"] is None and sp["reason"] == BR.BAD_HISTORY_REASON


def test_stored_day_is_the_date_part_never_et_converted():
    """A 00:00 stamp is that day — an ET conversion of a naive-UTC 00:00 would be the day before."""
    assert BR.stored_day(pd.Timestamp("2026-12-24 00:00")) == date(2026, 12, 24)
    assert BR.stored_day(pd.Timestamp("2026-12-23 05:00")) == date(2026, 12, 23)


def test_liquidity_short_history_is_null_never_illiquid():
    nr = {}
    f = frame_of(bars(date(2026, 12, 22), 49))
    out = BR.liquidity(f, nr, "liq")
    assert out["liquid"] is None and out["reason"] == BR.INSUFFICIENT_HISTORY and nr["liq.liquid"]
    thin = frame_of(bars(date(2026, 12, 22), 242, base=1.9, vol=20_000))     # ATCX-like: enough bars, thin
    out2 = BR.liquidity(thin, {}, "liq")
    assert out2["liquid"] is False and out2["reason"] != BR.INSUFFICIENT_HISTORY


def test_developing_week_never_feeds_an_ema_word():
    from chart_maps.ema_frames import ema_values
    f = frame_of(bars(date(2026, 12, 23), 260))                   # Wednesday: the week ending 12-25 is forming
    nr = {}
    wk = BR.weekly_block(f, date(2026, 12, 23), nr, "weekly")
    assert wk["developing"]["developing"] is True and wk["developing"]["week_end"] == "2026-12-25"
    assert wk["developing"]["sessions_so_far"] == 3
    assert wk["completed"]["week_end"] == "2026-12-18"
    rows = [r for r in BR.weekly_rows(f, date(2026, 12, 23)) if not r.get("developing")]
    assert wk["completed"]["ema9"] == ema_values([r["close"] for r in rows], span=9, min_periods=9)[-1]
    f2 = f.copy()
    f2.iloc[-1, f2.columns.get_loc("close")] = 999.0              # a wild developing week changes nothing completed
    wk2 = BR.weekly_block(f2, date(2026, 12, 23), {}, "weekly")
    assert wk2["completed"] == wk["completed"] and wk2["developing"]["close"] == 999.0


def test_returns_are_cut_to_the_common_last_date():
    from sepa.dual_momentum import _return_pct
    sym = frame_of(bars(date(2026, 12, 24), 300, seed=2))
    spy = frame_of(bars(date(2026, 12, 24), 300, seed=3))
    qqq = frame_of(bars(date(2026, 12, 23), 300, seed=4))       # ends a day earlier
    rc = BR.returns_on_common_date({"symbol": sym, "SPY": spy, "QQQ": qqq})
    assert rc["common_last_date"] == "2026-12-23"
    cut = BR.cut_through(sym, date(2026, 12, 23))
    assert rc["returns"]["return_1m"]["symbol"] == _return_pct(cut, 21)
    assert rc["returns"]["return_1m"]["symbol"] != _return_pct(sym, 21)


def test_load_meta_refuses_without_a_handle(monkeypatch):
    monkeypatch.setattr(prices, "_mongo_coll", None)
    called = []
    monkeypatch.setattr(prices, "_get_mongo", lambda: called.append(1))
    meta, why = BR.load_meta("TSTX")
    assert meta is None and why == BR.NO_HANDLE_REASON and called == []


# ── entry_context ─────────────────────────────────────────────────────────────────────────────────────────────────
DAY = "2026-12-22"
NOW = et(2026, 12, 22, 15, 0)


def b5(start_hm: str, n: int, *, low=0.395, high=0.42, day=DAY, overrides=None) -> list:
    h, m = map(int, start_hm.split(":"))
    out = []
    for i in range(n):
        t = datetime(2026, 1, 1, h, m) + timedelta(minutes=5 * i)
        stamp = f"{day} {t:%H:%M}"
        b = {"t": stamp, "o": 0.40, "h": high, "l": low, "c": 0.41, "v": 1000 + i}
        b.update((overrides or {}).get(stamp, {}))
        out.append(b)
    return out


def gg_read(sym, setups, bars5, *, stopped_today=None):
    d = {"_id": f"{DAY}|{sym}", "date": DAY, "symbol": sym, "setups": setups,
         "tile": {"bars5": bars5, "bars15": bars5[::3]}, "at": datetime(2026, 12, 22, 19, 55),
         "as_of_bar_t5": f"{DAY} 14:55"}
    if stopped_today is not None:
        d["stopped_today"] = stopped_today
    return d


def gg_setup(setup="reversal_squeeze", state="triggered", trigger=0.40, stop=0.3819, entry=f"{DAY} 11:05", **kw):
    r = {"setup": setup, "state": state, "frame": "5m", "trigger": trigger, "stop": stop, "entry_bar_t": entry,
         "criteria": [{"key": "k2", "label": "K2", "ok": True}], "missed": [], "unjudged": [], "reason": "",
         "as_of_bar_t": f"{DAY} 14:55"}
    r.update(kw)
    return r


def gg_alert(sym="NTZ", setup="reversal_squeeze", entry=f"{DAY} 11:05", trigger=0.40, stop=0.3819, prefix="GG:"):
    return {"_id": f"{prefix}{DAY}|{sym}|{setup}", "date": DAY, "symbol": sym, "setup": setup, "entry_bar_t": entry,
            "trigger": trigger, "stop": stop, "frame": "5m"}


def seed_prices(w, sym="NTZ", last=date(2026, 12, 22), cached=None):
    c = cached if cached is not None else ep(2026, 12, 22, 12, 21)
    w.price(sym, bars(last, 300, seed=7), c)
    for s, seed in (("SPY", 8), ("QQQ", 9), ("XLV", 10)):
        w.price(s, bars(date(2026, 12, 22), 300, seed=seed), c)


def test_entry_context_serves_the_stored_read_and_the_alert_plan(w, no_events):
    seed_prices(w)
    w.put("gajjala_reads", gg_read("NTZ", {"reversal_squeeze": gg_setup()}, b5("09:35", 64)))
    w.put("gajjala_alerts", gg_alert())
    w.put("companies", {"_id": "c1", "symbol": "NTZ", "sector": "Healthcare"})
    out = EC.read(w.rdb, NOW, {"symbol": "ntz", "strategy": "gajjala"})
    d = out["data"]
    assert out["status"] == "ok" and d["symbol"] == "NTZ"
    row = d["setups"]["rows"][0]
    assert row["plan"]["state"] == "ok" and row["plan"]["trigger"] == 0.40 and row["plan"]["side"] == "long"
    assert row["entry_bar"]["close_utc"] == "2026-12-22T16:05:00+00:00"
    assert row["entry_bar"]["open_utc"] == "2026-12-22T16:00:00+00:00"
    st = d["stop_touch"]["by_setup"]["reversal_squeeze"]
    assert st["plan_basis"] == "aplus_alert" and st["plan"]["stop"] == 0.3819
    assert st["touched"] is False and st["bars_checked"] > 0
    assert d["quote"] is None and out["null_reasons"]["quote"] == EC.QUOTE_REASON
    assert d["relative_strength"]["sector_etf"] == "XLV"
    assert d["daily"]["partial_bar"]["date"] == "2026-12-22"             # today's bar served apart
    assert d["daily"]["last_closed_bar"]["date"] == "2026-12-21"
    assert d["daily"]["last_closed_bar"]["closed_basis"] == "not_provable"
    assert len(d["last_bars"]["frames"]["5m"]) == EC.LAST_BARS_N
    assert no_events.calls and no_events.calls[0]["symbol"] == "NTZ" and no_events.calls[0]["since"] == DAY
    assert E.size_of(E.scrub(d)) <= E.DATA_CAP_BYTES
    w.clean()


def test_the_entry_bar_itself_never_counts_as_a_touch():
    bars5 = b5("10:55", 6, overrides={f"{DAY} 11:05": {"l": 0.30}})   # the entry bar dips below the stop
    plan = {"state": "ok", "stop": 0.3819}
    t = EC.stop_touch(side="long", plan=plan, entry_bar_t=f"{DAY} 11:05", bars5=bars5)
    assert t["touched"] is False and t["bars_checked"] == 3        # 11:10, 11:15, 11:20 opened at/after 11:05


def test_a_later_low_at_the_stop_is_a_touch():
    bars5 = b5("10:55", 8, overrides={f"{DAY} 11:25": {"l": 0.3819}})
    t = EC.stop_touch(side="long", plan={"state": "ok", "stop": 0.3819}, entry_bar_t=f"{DAY} 11:05", bars5=bars5)
    assert t["touched"] is True and t["first_touch_bar"]["t"] == f"{DAY} 11:25"


def test_a_shorts_stop_is_tested_on_highs():
    plan = {"state": "ok", "stop": 78.44}
    lows = b5("10:15", 6, low=70.0, high=78.40)                     # lows far below: irrelevant for a short
    t = EC.stop_touch(side="short", plan=plan, entry_bar_t=f"{DAY} 10:20", bars5=lows)
    assert t["touched"] is False
    highs = b5("10:15", 6, low=77.0, high=78.40, overrides={f"{DAY} 10:35": {"h": 78.44}})
    t2 = EC.stop_touch(side="short", plan=plan, entry_bar_t=f"{DAY} 10:20", bars5=highs)
    assert t2["touched"] is True and t2["first_touch_bar"]["t"] == f"{DAY} 10:35"


def test_bars_that_do_not_reach_back_give_null():
    t = EC.stop_touch(side="long", plan={"state": "ok", "stop": 0.38}, entry_bar_t=f"{DAY} 11:05",
                      bars5=b5("12:00", 5))
    assert t["touched"] is None and t["reason"] == EC.NOT_REACHED


def test_bars_ending_at_the_entry_bar_give_null_never_false():
    """Refix 2026-12-24: no bar after the entry bar = nothing checked = touched null, not 'the stop held'."""
    bars5 = b5("10:55", 3)                                           # 10:55, 11:00, 11:05 = ends AT the entry bar
    t = EC.stop_touch(side="long", plan={"state": "ok", "stop": 0.38}, entry_bar_t=f"{DAY} 11:05", bars5=bars5)
    assert t["touched"] is None and t["touched"] is not False
    assert t["bars_checked"] == 0 and t["reason"] == EC.NO_BAR_AFTER_ENTRY and t["first_touch_bar"] is None


def test_bars_without_a_usable_low_are_not_counted_and_give_null():
    over = {f"{DAY} 11:10": {"l": None}, f"{DAY} 11:15": {"l": float("nan")}, f"{DAY} 11:20": {"l": True}}
    bars5 = b5("10:55", 6, overrides=over)                           # every bar after the entry lacks a usable low
    t = EC.stop_touch(side="long", plan={"state": "ok", "stop": 0.38}, entry_bar_t=f"{DAY} 11:05", bars5=bars5)
    assert t["touched"] is None and t["bars_checked"] == 0 and t["reason"] == EC.NO_BAR_AFTER_ENTRY


def test_a_missing_low_is_skipped_but_a_usable_bar_still_answers_false():
    bars5 = b5("10:55", 6, overrides={f"{DAY} 11:10": {"l": None}})
    t = EC.stop_touch(side="long", plan={"state": "ok", "stop": 0.38}, entry_bar_t=f"{DAY} 11:05", bars5=bars5)
    assert t["touched"] is False and t["bars_checked"] == 2 and t["reason"] is None   # 11:15, 11:20 only


def test_a_short_with_no_usable_high_after_entry_gives_null():
    bars5 = b5("10:15", 4, low=77.0, high=78.40, overrides={f"{DAY} 10:25": {"h": None}, f"{DAY} 10:30": {"h": "x"}})
    t = EC.stop_touch(side="short", plan={"state": "ok", "stop": 78.44}, entry_bar_t=f"{DAY} 10:20", bars5=bars5)
    assert t["touched"] is None and t["bars_checked"] == 0 and t["reason"] == EC.NO_BAR_AFTER_ENTRY


def test_a_plan_that_is_not_ok_gives_null():
    t = EC.stop_touch(side="long", plan={"state": "zero_distance", "stop": 1.92}, entry_bar_t=f"{DAY} 11:05",
                      bars5=b5("10:55", 6))
    assert t["touched"] is None and "zero_distance" in t["reason"]


def test_a_reformed_card_gives_null_never_the_old_stop(w, no_events):
    """C21: NTZ after the stop — the card re-formed (trigger 0.445, stop null, no entry bar)."""
    seed_prices(w)
    re = gg_setup(state="forming", trigger=0.445, stop=None, entry=None)
    w.put("gajjala_reads", gg_read("NTZ", {"reversal_squeeze": re}, b5("09:35", 64),
                                   stopped_today={"reversal_squeeze": f"{DAY} 11:05"}))
    w.put("gajjala_alerts", gg_alert())
    st = EC.read(w.rdb, NOW, {"symbol": "NTZ", "strategy": "gajjala"})["data"]["stop_touch"]["by_setup"]
    item = st["reversal_squeeze"]
    assert item["touched"] is None and item["reason"] == EC.REFORMED and item["plan"] is None
    w.clean()


def test_an_entry_without_its_own_alert_row_has_no_plan(w, no_events):
    seed_prices(w)
    w.put("gajjala_reads", gg_read("NTZ", {"reversal_squeeze": gg_setup(entry=f"{DAY} 13:15")}, b5("09:35", 64)))
    w.put("gajjala_alerts", gg_alert(entry=f"{DAY} 11:05"))               # the FIRST cycle's alert
    item = EC.read(w.rdb, NOW, {"symbol": "NTZ", "strategy": "gajjala"})["data"]["stop_touch"]["by_setup"][
        "reversal_squeeze"]
    assert item["touched"] is None and item["reason"] == EC.NO_ENTRY_PLAN and item["plan"] is None


def test_scanner_and_bars_disagreeing_shows_both(w, no_events):
    seed_prices(w)
    w.put("gajjala_reads", gg_read("NTZ", {"reversal_squeeze": gg_setup(state="stopped")}, b5("09:35", 64)))
    w.put("gajjala_alerts", gg_alert())
    out = EC.read(w.rdb, NOW, {"symbol": "NTZ", "strategy": "gajjala"})
    item = out["data"]["stop_touch"]["by_setup"]["reversal_squeeze"]
    assert item["scanner_stopped"] is True and item["touched"] is False
    assert any("the scanner says stopped" in n for n in out["notes"])


def test_scanner_stopped_with_no_bar_after_entry_adds_no_disagreement_note(w, no_events):
    """Refix 2026-12-24: no evidence = no 'scanner says stopped, bars say not touched' note."""
    seed_prices(w)
    w.put("gajjala_reads", gg_read("NTZ", {"reversal_squeeze": gg_setup(state="stopped")}, b5("09:35", 19)))
    w.put("gajjala_alerts", gg_alert())                              # 09:35 + 18×5 min = 11:05, the entry bar
    out = EC.read(w.rdb, NOW, {"symbol": "NTZ", "strategy": "gajjala"})
    item = out["data"]["stop_touch"]["by_setup"]["reversal_squeeze"]
    assert item["scanner_stopped"] is True and item["touched"] is None and item["bars_checked"] == 0
    assert item["reason"] == EC.NO_BAR_AFTER_ENTRY
    assert out["null_reasons"]["stop_touch.by_setup.*.touched"] == EC.NO_BAR_AFTER_ENTRY
    assert not any("the scanner says stopped" in n for n in out["notes"])
    w.clean()


def test_not_read_today_is_no_data_not_a_no_signal(w, no_events):
    seed_prices(w)
    out = EC.read(w.rdb, NOW, {"symbol": "NTZ", "strategy": "luk_long"})
    assert out["data"]["setups"]["status"] == "no_data"
    assert out["data"]["setups"]["reason"] == EC.NOT_READ_REASON
    assert out["data"]["daily"]["status"] == "ok"
    assert out["null_reasons"]["liquidity.session_volume"] == EC.LUK_NO_SESSION_VOL


def test_stockfessor_has_no_reads_and_no_price_history_is_no_data(w, no_events):
    out = EC.read(w.rdb, NOW, {"symbol": "ZZZZ", "strategy": "stockfessor"})
    assert out["status"] == "no_data" and out["notes"][0] == E.NO_DATA_NOTE
    assert out["data"]["setups"]["reason"] == EC.SF_NOT_STORED
    assert out["data"]["daily"]["reason"] == BR.NO_HISTORY_REASON


def test_cached_at_zero_is_no_data_with_the_bad_history_reason(w, no_events):
    w.price("NTZ", bars(date(2026, 12, 22), 300), 0)
    out = EC.read(w.rdb, NOW, {"symbol": "NTZ", "strategy": "gajjala"})
    assert out["data"]["daily"] == {"status": "no_data", "reason": BR.BAD_HISTORY_REASON}


def test_luk_short_reads_its_own_collections_and_plans_on_the_short_side(w, no_events):
    seed_prices(w, sym="GDX")
    r = {"setup": "pullback_short", "state": "triggered", "frame": "5m", "trigger": 78.16, "stop": 78.44,
         "entry_bar_t": f"{DAY} 10:20", "side": "short", "criteria": [], "as_of_bar_t": f"{DAY} 14:55"}
    doc = {"_id": f"{DAY}|GDX", "date": DAY, "symbol": "GDX", "setups": {"pullback_short": r},
           "tile": {"bars5": b5("09:35", 60, low=77.0, high=78.3)}, "at": datetime(2026, 12, 22, 19, 55)}
    w.put("luk_short_reads", doc)
    w.put("luk_short_alerts", {"_id": f"SHADOW:LUK:{DAY}|GDX|pullback_short", "date": DAY, "symbol": "GDX",
                               "setup": "pullback_short", "entry_bar_t": f"{DAY} 10:20", "trigger": 78.16,
                               "stop": 78.44, "side": "short"})
    d = EC.read(w.rdb, NOW, {"symbol": "GDX", "strategy": "luk_short"})["data"]
    assert d["setups"]["rows"][0]["plan"]["side"] == "short" and d["setups"]["rows"][0]["plan"]["state"] == "ok"
    item = d["stop_touch"]["by_setup"]["pullback_short"]
    assert item["plan_basis"] == "aplus_alert" and item["touched"] is False
    w.clean()


def test_closed_levels_never_sees_a_partial_bar(w, no_events, monkeypatch):
    from supply_demand import key_levels as KL
    seen = []
    real = KL.closed_levels

    def spy(symbol, df, *, frame, session, closed=None):
        seen.append(closed)
        return real(symbol, df, frame=frame, session=session, closed=closed)
    monkeypatch.setattr(KL, "closed_levels", spy)
    seed_prices(w)                                                    # 12-22 cached 12:21: partial
    EC.read(w.rdb, NOW, {"symbol": "NTZ", "strategy": "gajjala"})
    assert seen and seen[0] is not None
    assert BR.last_day(seen[0]) == date(2026, 12, 21)
    # an EARLIER day's partial bar (doc never re-written) is cut too, read two days later
    w.price("NTZ", bars(date(2026, 12, 22), 300, seed=7), ep(2026, 12, 22, 12, 21))
    seen.clear()
    EC.read(w.rdb, et(2026, 12, 24, 10, 0), {"symbol": "NTZ", "strategy": "gajjala"})
    assert BR.last_day(seen[0]) == date(2026, 12, 21)


def test_bad_arguments_are_refused():
    for args, code in (({"symbol": "NTZ", "strategy": "luk"}, "unknown_strategy"),
                       ({"symbol": "NTZ", "strategy": "gajjala", "setup": "pullback_short"}, "unknown_setup"),
                       ({"symbol": "not a ticker", "strategy": "gajjala"}, "bad_symbol"),
                       ({"strategy": "gajjala"}, "missing_argument")):
        with pytest.raises(T.BadArgument) as ei:
            EC.read(D.ReadDb(FakeDb()), NOW, args)
        assert ei.value.code == code


# ── ticker_context ────────────────────────────────────────────────────────────────────────────────────────────────
def seed_scan(w, *, with_row=True):
    w.put("scan_runs", {"_id": "run2", "generated_at": 1798142490, "date_et": "2026-12-22", "universe_size": 2718,
                        "analyzed": 1849}, {"_id": "run1", "generated_at": 1798000000, "date_et": "2026-12-21",
                                            "universe_size": 2700, "analyzed": 1800})
    old = {"_id": "s1", "scan_run_id": "run1", "generated_at": 1798000000, "date_et": "2026-12-21", "symbol": "XERS",
           "score": 80.0, "rs_rank": 97, "stage": 2, "fundamentals": {"y_eps_growth_pct": 26.7, "eps_q_series": [1]}}
    w.put("candidate_snapshots", old)
    if with_row:
        new = dict(old, _id="s2", scan_run_id="run2", generated_at=1798142490, date_et="2026-12-22", rs_rank=99)
        w.put("candidate_snapshots", new)


def test_ticker_summary_in_the_scan_drops_the_series(w, no_events):
    seed_prices(w, sym="XERS")
    seed_scan(w)
    out = TC.read(w.rdb, NOW, {"symbol": "XERS"})
    s = out["data"]["sepa"]
    assert s["status"] == "ok" and s["row"]["rs_rank"] == 99 and s["row"]["stage"] == 2
    assert "eps_q_series" not in s["row"]["fundamentals"]
    assert TC.NEWS_NOTE in out["notes"]
    w.clean()


def test_ticker_not_in_the_latest_scan_is_no_data_with_live_numbers_and_a_dated_older_row(w, no_events):
    seed_prices(w, sym="XERS")
    seed_scan(w, with_row=False)
    s = TC.read(w.rdb, NOW, {"symbol": "XERS"})["data"]["sepa"]
    assert s["status"] == "no_data" and s["reason"] == "not analyzed in the latest scan (869 of 2,718 names were not)"
    assert s["older_snapshot"]["date_et"] == "2026-12-21" and "OLDER" in s["older_snapshot"]["note"]


def test_no_news_rows_is_never_no_news_and_missing_stores_are_not_covered(w, no_events):
    seed_prices(w, sym="XERS")
    d = TC.read(w.rdb, NOW, {"symbol": "XERS"})["data"]
    assert d["news"]["status"] == "no_data" and d["news"]["rows"] == []
    assert "absence is not no news" in d["news"]["reason"] and d["news"]["note"] == TC.NEWS_NOTE
    for k in ("earnings", "dilution", "short_interest", "filings"):
        assert d[k]["status"] == "no_data" and d[k]["reason"] == TC.NOT_COVERED
    assert "never no dilution" in d["dilution"]["note"]


def test_ticker_reads_the_stored_stores(w, no_events):
    seed_prices(w, sym="XERS")
    w.put("earnings_calendar", {"_id": "XERS", "fetched_at": 1797979736, "next_date": "2027-03-04", "when": None,
                                "last_report": {"date": "2026-11-05", "when": "BMO", "surprise_pct": 124.97}})
    w.put("short_interest_latest", {"_id": "XERS", "v": 2, "settlement_date": "2026-11-30", "pct_of_float": 5.71})
    w.put("insider_cache", {"_id": "XERS", "computed_at": 1798133498,
                            "recent_filings": {"form4": [{"form": "4", "filed": "2026-12-02", "url": "u",
                                                          "is_sell": True}], "13d": [], "13g": []}})
    w.put("si_share_basis", {"_id": "XERS", "splits": {"since": "2026-10-31", "rows": [], "status": "ok"},
                             "sec": {"covers": [{"as_of": "2026-10-31", "shares": 182700038}],
                                     "filings": [{"form": "8-K", "filed": "2026-11-23"}]}})
    w.put("med_catalyst_events", {"_id": "XERS|deal|2026-09-30", "ticker": "XERS", "event_type": "deal",
                                  "headline": "approach", "published_at": datetime(2026, 9, 29, 20, 17)})
    d = TC.read(w.rdb, NOW, {"symbol": "XERS"})["data"]
    assert d["earnings"]["status"] == "ok" and d["earnings"]["fresh"]["known"] is True
    assert d["short_interest"]["pct_of_float"] == 5.71 and "v" not in d["short_interest"]
    assert d["filings"]["insider"]["form4"][0]["is_sell"] is True and "url" not in d["filings"]["insider"]["form4"][0]
    assert d["filings"]["sec"]["filings"][0]["form"] == "8-K" and d["dilution"]["filings_on_file_n"] == 1
    assert d["dilution"]["shares_yoy"] is None                        # board_metrics absent → reason, not 0
    assert d["news"]["rows"][0]["kind"] == "deal" and d["news"]["status"] == "ok"
    w.clean()


def _page_all(w, args, now=NOW):
    seen, pages, cur = [], [], ""
    for _ in range(200):
        out = TC.read(w.rdb, now, dict(args, cursor=cur))
        pages.append(out["data"]["bars"])
        seen += out["data"]["bars"]
        cur = out["data"]["page"]["next_cursor"]
        if not out["data"]["page"]["has_more"]:
            break
    return seen, pages


def test_daily_bars_page_newest_first_without_loss_and_flag_the_partial(w, monkeypatch):
    seed_prices(w, sym="XERS")
    monkeypatch.setattr(E, "DATA_CAP_BYTES", 3000)
    seen, pages = _page_all(w, {"symbol": "XERS", "section": "daily_bars"})
    dates = [b["date"] for b in seen]
    assert len(pages) > 3 and len(dates) == len(set(dates)) == 300
    assert pages[0][-1]["date"] == "2026-12-22" and pages[0][-1]["partial"] is True
    assert all(p == sorted(p, key=lambda b: b["date"]) for p in pages)               # ascending inside a page
    assert pages[0][0]["date"] > pages[1][-1]["date"]                                # newest page first
    assert sum(1 for b in seen if b.get("partial")) == 1


def test_a_restamped_doc_expires_the_cursor_and_bad_cursors_are_coded(w, monkeypatch):
    seed_prices(w, sym="XERS")
    monkeypatch.setattr(E, "DATA_CAP_BYTES", 3000)
    first = TC.read(w.rdb, NOW, {"symbol": "XERS", "section": "daily_bars"})
    cur = first["data"]["page"]["next_cursor"]
    w.price("XERS", bars(date(2026, 12, 22), 300, seed=7), ep(2026, 12, 22, 13, 21))
    with pytest.raises(PG.CursorError) as ei:
        TC.read(w.rdb, NOW, {"symbol": "XERS", "section": "daily_bars", "cursor": cur})
    assert ei.value.code == "cursor_expired"
    with pytest.raises(PG.CursorError) as ei2:
        TC.read(w.rdb, NOW, {"symbol": "XERS", "section": "weekly_bars", "cursor": cur})   # other filters
    assert ei2.value.code == "cursor_mismatch"
    with pytest.raises(PG.CursorError) as ei3:
        TC.read(w.rdb, NOW, {"symbol": "XERS", "section": "daily_bars", "cursor": cur[:-3] + "AAA"})
    assert ei3.value.code == "bad_cursor"
    with pytest.raises(T.BadArgument):
        TC.read(w.rdb, NOW, {"symbol": "XERS", "section": "summary", "cursor": cur})
    with pytest.raises(T.BadArgument):
        TC.read(w.rdb, NOW, {"symbol": "XERS", "section": "minute_bars"})


def test_weekly_bars_flag_the_developing_week_and_leave_the_partial_day_out(w):
    seed_prices(w, sym="XERS")
    out = TC.read(w.rdb, NOW, {"symbol": "XERS", "section": "weekly_bars"})
    rows = out["data"]["bars"]
    assert rows[-1]["developing"] is True and rows[-1]["week_end"] == "2026-12-25"
    assert rows[-1]["sessions_so_far"] == 1                          # Monday 12-21 only: Tuesday's bar is partial
    assert not any(r.get("developing") for r in rows[:-1])


# ── breakouts (§2.5) ──────────────────────────────────────────────────────────────────────────────────────────────
SPIKES = (5, 40, 80, 130, 190, 230)


def test_breakouts_equal_the_tab_function_field_by_field(w, monkeypatch):
    bl = bars(date(2026, 12, 22), 300, seed=11, spikes=SPIKES)
    w.price("TSTB", bl, ep(2026, 12, 22, 16, 5))
    w2 = w
    meta = prices.cached_frame_meta("TSTB")
    monkeypatch.setattr(prices, "load_prices", lambda sym, *a, **k: meta["frame"])
    ui = REAL_HISTORY("TSTB")                                        # the UI function on the same stored frame
    assert ui["ok"] is True and ui["breakouts"]
    out = BK.read(w2.rdb, NOW, {"symbol": "TSTB"})
    d = out["data"]
    for k in ("last_close", "breakout_count", "window_bars", "avg_vol_50", "climax_distribution"):
        assert d[k] == ui[k], k
    assert [{k: b[k] for k in ("date", "close", "volume", "vol_ratio", "footprint")} for b in d["breakouts"]] == \
        list(reversed(ui["breakouts"]))
    em = ui["emerging"]
    assert all(d["latest_emerging"][k] == em.get(k) for k in d["latest_emerging"])
    assert all(b["pivot"] is None for b in d["breakouts"]) and out["null_reasons"]["breakouts[].pivot"] == BK.PIVOT_REASON
    assert all(b["accumulation_score"] == b["footprint"]["strength"] for b in d["breakouts"])
    assert BK.INSTITUTIONAL_NOTE in out["notes"] and d["last_bar_partial"] is False
    w2.clean()


def test_breakouts_keep_a_partial_bar_and_say_so(w):
    bl = bars(date(2026, 12, 22), 300, seed=11, spikes=SPIKES)
    w.price("TSTB", bl, ep(2026, 12, 22, 12, 21))
    out = BK.read(w.rdb, NOW, {"symbol": "TSTB"})
    d = out["data"]
    assert d["last_bar_partial"] is True and d["partial_as_of"] and BK.PARTIAL_NOTE in out["notes"]
    assert d["bars_through"] == "2026-12-22"                         # the numbers still include it (= the UI)
    assert d["last_close"] == bl[-1]["close"]


def test_breakouts_page_by_date_and_expire_on_a_restamp(w, monkeypatch):
    bl = bars(date(2026, 12, 22), 300, seed=11, spikes=SPIKES)
    w.price("TSTB", bl, ep(2026, 12, 22, 16, 5))
    full = BK.read(w.rdb, NOW, {"symbol": "TSTB"})["data"]["breakouts"]
    assert len(full) >= 3
    monkeypatch.setattr(E, "DATA_CAP_BYTES", 2200)
    got, cur = [], ""
    for _ in range(50):
        out = BK.read(w.rdb, NOW, {"symbol": "TSTB", "cursor": cur})
        got += out["data"]["breakouts"]
        cur = out["data"]["page"]["next_cursor"]
        if not out["data"]["page"]["has_more"]:
            break
    assert [b["date"] for b in got] == [b["date"] for b in full]
    first = BK.read(w.rdb, NOW, {"symbol": "TSTB"})
    assert first["data"]["page"]["has_more"] is True
    w.price("TSTB", bl, ep(2026, 12, 22, 17, 0))
    with pytest.raises(PG.CursorError) as ei:
        BK.read(w.rdb, NOW, {"symbol": "TSTB", "cursor": first["data"]["page"]["next_cursor"]})
    assert ei.value.code == "cursor_expired"


def test_breakouts_without_history_or_with_bad_history_are_no_data(w):
    out = BK.read(w.rdb, NOW, {"symbol": "ZZZZ"})
    assert out["status"] == "no_data" and out["null_reasons"]["data"] == BR.NO_HISTORY_REASON
    w.price("TSTB", bars(date(2026, 12, 22), 300), 0)
    out2 = BK.read(w.rdb, NOW, {"symbol": "TSTB"})
    assert out2["status"] == "no_data" and out2["null_reasons"]["data"] == BR.BAD_HISTORY_REASON


def test_served_text_never_says_the_b_word(w, no_events):
    seed_prices(w)
    w.put("gajjala_reads", gg_read("NTZ", {"reversal_squeeze": gg_setup()}, b5("09:35", 64)))
    blobs = [EC.read(w.rdb, NOW, {"symbol": "NTZ", "strategy": "gajjala"}),
             TC.read(w.rdb, NOW, {"symbol": "NTZ"}), BK.read(w.rdb, NOW, {"symbol": "NTZ"})]
    import json
    for b in blobs:
        txt = json.dumps(E.scrub(b)).lower()
        assert "bounce" not in txt
    for mod in (BR, EC, TC, BK):
        consts = [v for k, v in vars(mod).items() if k.isupper() and isinstance(v, str)]
        assert not any("bounce" in c.lower() for c in consts)
