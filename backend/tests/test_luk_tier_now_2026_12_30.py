"""🥇 Luk tier boxes — today's stored facts beside the dated daily tier (Ajay via Dot 2026-12-30, spec luk-tier-fresh WP-BE).

"Preserve completed daily tier/prior close as dated historical, show separate cached/WS current price + RTH VWAP, timestamp,
per-ticker stale/unavailable/no-print ... retain original trigger/stop ... no new provider calls or forced scan."

Fake stores only: no network, no database. The switch is off for the whole suite (tests/conftest.py); each test here turns
it on. NEGATIVES: an old print under a new stamp, a read that stopped before the open, a bad bar, a dead store, a year
without a calendar, the cache's own average, the switch off, and a planted proof that every source guard bites."""
from __future__ import annotations

import ast
import json
import math
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from chart_maps import api as API
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import store as GS
from chart_maps.luk import constants as LC
from chart_maps.luk import sector_undercuts_view as SV
from chart_maps.luk import shorts as SH
from chart_maps.luk import store as LS
from chart_maps.luk import tab as LT
from chart_maps.luk import tier_boxes as TB
from chart_maps.luk import tier_now as TN
from daytrading.indicators import vwap_session
from rotation.api import _scrub
from supply_demand import bounce_room, index_header
from tests.test_gajjala_tab import run_route

ET = ZoneInfo("America/New_York")
DAY = date(2026, 12, 30)                                        # a Wednesday, a full session
NOW = datetime(2026, 12, 30, 10, 7, tzinfo=ET)
PULL = "pullback_reversal"


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.setattr(LC, "LUK_TIER_NOW_ON", True)
    monkeypatch.setattr(LC, "LUK_TIER_BOXES_ON", True)


def ms(at: datetime) -> int:
    return int(at.timestamp() * 1000)


def et(hhmm: str, day: date = DAY, sec: int = 0) -> datetime:
    return datetime.combine(day, datetime.strptime(hhmm, "%H:%M").time(), tzinfo=ET).replace(second=sec)


def bar(hhmm, c=10.0, v=100.0, day=DAY, **kw):
    return {"t": f"{day.isoformat()} {hhmm}", "o": c, "h": c + 0.2, "l": c - 0.1, "c": c, "v": v, **kw}


def bars(first="09:35", n=6, day=DAY, start=10.0):
    at = et(first, day)
    return [bar((at + timedelta(minutes=5 * i)).strftime("%H:%M"), start + 0.1 * i, 100.0 + 10 * i, day) for i in range(n)]


def read(sym="AAA", b=None, at="10:06", day=DAY, sec=10, **kw):
    """A stored `luk_reads` doc; `at` as Mongo returns it: naive UTC."""
    stamp = None if at is None else et(at, day, sec).astimezone(timezone.utc).replace(tzinfo=None)
    return {"_id": f"{day.isoformat()}|{sym}", "symbol": sym, "date": day.isoformat(), "at": stamp,
            "tile": {"bars5": bars() if b is None else b}, "setups": {}, **kw}


def quote(sym="AAA", price=10.44, at=None, **kw):
    return {"symbol": sym, "price": price, "source": "massive_ws", "trade_ts": ms(at or et("10:05", sec=40)),
            "ts": NOW.timestamp(), "vwap": 77.77, **kw}


def go(docs=(), quotes=(), syms=("AAA",), now=NOW, splits=None, **kw):
    kw.setdefault("reads_fn", lambda session, names: list(docs))
    kw.setdefault("quotes_fn", lambda names: list(quotes))
    kw.setdefault("splits_fn", lambda names: splits or {})
    return TN.block(list(syms) if syms is not None else None, now, **kw)


def one(*a, **kw):
    return go(*a, **kw)["names"]["AAA"]


# ── 1 the shape and the limits ─────────────────────────────────────────────────────────────────────────────────
def test_the_keys_their_order_and_the_limits_are_the_named_constants():
    out = go([read()], [quote()])
    assert tuple(out) == TN.KEYS == (
        "state", "fault_text", "server_ms", "session", "open_ms", "first_bar_ms", "close_ms", "next_session_ms",
        "stream_sec", "stored_sec", "reask_sec", "near_pct", "names")
    assert tuple(out["names"]["AAA"]) == TN.NAME_KEYS == (
        "stored", "stored_why", "read_ms", "cached", "vwap", "vwap_why", "plan", "split_today")
    assert (out["stream_sec"], out["stored_sec"], out["reask_sec"]) == (
        bounce_room.STALE_PRINT_SEC, GC.STALE_AFTER_SEC, GC.PASS_CADENCE_SEC)
    assert out["near_pct"] is None and LC.LUK_TIER_NEAR_PCT is None
    assert out["state"] == "ok" and out["fault_text"] is None and out["server_ms"] == ms(NOW)
    json.dumps(out, allow_nan=False)


def test_the_switch_ships_on_in_the_source_and_needs_both():
    tree = ast.parse(open(LC.__file__, encoding="utf-8").read())
    got = {n.targets[0].id: n.value for n in tree.body if isinstance(n, ast.Assign)}
    assert ast.literal_eval(got["LUK_TIER_NOW_ON"]) is True and ast.literal_eval(got["LUK_TIER_NEAR_PCT"]) is None
    assert TN.on() is True


@pytest.mark.parametrize("name", ["LUK_TIER_NOW_ON", "LUK_TIER_BOXES_ON"])
def test_negative_either_switch_turns_it_off(monkeypatch, name):
    monkeypatch.setattr(LC, name, False)
    assert TN.on() is False


# ── 2 the stored close ─────────────────────────────────────────────────────────────────────────────────────────
def test_the_stored_close_is_the_one_the_undercut_view_reads():
    doc = read()
    last = SV._last_today(doc, DAY)
    n = one([doc])
    assert n["stored"] == {"price": last["price"], "at_ms": ms(et(last["at"]))} == {"price": 10.5, "at_ms": ms(et("10:00"))}
    assert n["stored_why"] is None and n["read_ms"] == ms(et("10:06", sec=10))


@pytest.mark.parametrize("at", [et("10:06"), et("10:06").astimezone(timezone.utc), et("10:06").astimezone(timezone.utc).replace(tzinfo=None)])
def test_the_read_time_is_the_docs_own_aware_or_naive_utc(at):
    assert one([dict(read(), at=at)])["read_ms"] == ms(et("10:06"))


def test_negative_a_premarket_or_after_hours_bar_never_becomes_the_close():
    b = [bar("08:30", 99, s="pre"), bar("09:30", 98, s="pre")] + bars() + [bar("16:05", 97, s="post"), bar("17:30", 96, s="post")]
    n = one([read(b=b, at="17:31")], now=et("17:35"))
    assert n["stored"] == {"price": 10.5, "at_ms": ms(et("10:00"))} and n["vwap"]["at_ms"] == ms(et("10:00"))


# ── 3 the VWAP ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_vwap_is_the_short_cards_engine_on_the_same_rows():
    rows = bars()
    idx = pd.to_datetime([et(b["t"][11:]) - timedelta(minutes=5) for b in rows], utc=True).tz_localize(None)
    raw = pd.DataFrame({"high": [b["h"] for b in rows], "low": [b["l"] for b in rows], "close": [b["c"] for b in rows],
                        "volume": [b["v"] for b in rows], "session": "rth"}, index=idx)
    engine = list(SH.rth_vwap(SimpleNamespace(raw=raw, session=DAY.isoformat())).values())[-1]
    got, why = TN.vwap_of([bar("08:30", 50, s="pre")] + rows + [bar("16:05", 50, s="post")], DAY)
    assert why is None and got == {"value": engine, "at_ms": ms(et("10:00"))}
    assert engine == vwap_session(raw, session="rth").iloc[-1]
    by_hand = sum((b["h"] + b["l"] + b["c"]) / 3 * b["v"] for b in rows) / sum(b["v"] for b in rows)
    assert got["value"] == pytest.approx(by_hand, abs=1e-9)


def test_a_half_day_stops_at_thirteen_hundred():
    half = date(2026, 12, 24)
    b = [bar("09:35", 10, day=half), bar("13:00", 11, day=half), bar("13:05", 90, day=half)]
    n = one([read(b=b, at="13:06", day=half)], now=et("13:30", half))
    assert n["stored"] == {"price": 11.0, "at_ms": ms(et("13:00", half))} and n["vwap"]["at_ms"] == ms(et("13:00", half))
    assert n["vwap"]["value"] < 12
    assert go(now=et("13:30", half))["close_ms"] == ms(et("13:00", half))


@pytest.mark.parametrize("b,why", [
    (bars("09:40"), "no_open_bar"),
    ([dict(x, v=0.0) for x in bars()], "no_volume"),
    ([dict(bars()[0], h=math.nan)] + bars()[1:], "unreadable"),
    ([dict(bars()[0], v=None)] + bars()[1:], "unreadable"),
    ([dict(bars()[0], v=-1)] + bars()[1:], "unreadable"),
    (bars() + [bars()[-1]], "unreadable"),                      # a repeated stamp
    ("junk", "unreadable")])
def test_negative_no_vwap_is_said_with_its_reason(b, why):
    assert TN.vwap_of(b, DAY) == (None, why)
    if why in ("no_open_bar", "no_volume"):
        n = one([read(b=b)])
        assert n["vwap"] is None and n["vwap_why"] == why and n["stored"] is not None, "the close is still the close"


def test_negative_an_rth_bar_with_a_bad_close_is_unreadable_not_no_print():
    for bad in (None, 0, -1, math.nan, math.inf, "x"):
        n = one([read(b=bars()[:-1] + [dict(bar("10:00"), c=bad)])])
        assert (n["stored"], n["stored_why"], n["vwap"], n["vwap_why"]) == (None, "unreadable", None, "unreadable"), bad


# ── 4 the plan ─────────────────────────────────────────────────────────────────────────────────────────────────
def setup(**kw):
    return {"setups": {PULL: {"state": "triggered", "trigger": 14.3312, "stop": 14.17, "entry_bar_t": f"{DAY} 09:37",
                              "as_of_bar_t": f"{DAY} 10:00", **kw}}}


@pytest.mark.parametrize("state", ["aplus", "triggered", "forming", "listed", "stopped"])
def test_the_plan_is_the_stored_numbers_unchanged(state):
    n = one([read(**setup(state=state))])
    assert n["plan"] == {"setup": PULL, "trigger": 14.3312, "stop": 14.17, "at_ms": ms(et("09:37")), "stopped": state == "stopped"}


def test_the_plan_time_falls_back_to_the_read_bar_and_a_missing_stop_is_null():
    p = one([read(**setup(entry_bar_t=None, stop=None))])["plan"]
    assert p["at_ms"] == ms(et("10:00")) and p["stop"] is None


@pytest.mark.parametrize("kw", [{"state": "none"}, {"state": None}, {"trigger": None}, {"trigger": 0}, {"trigger": True},
                                {"trigger": math.nan}])
def test_negative_no_setup_or_no_trigger_is_no_plan(kw):
    assert one([read(**setup(**kw))])["plan"] is None


def test_negative_another_setups_levels_are_never_the_plan():
    assert one([read(setups={"opening_range_high": {"state": "aplus", "trigger": 9.0, "stop": 8.0}})])["plan"] is None
    assert TN.plan_of(None) is None and TN.plan_of({"setups": "junk"}) is None


# ── 5 and 15 the routes ────────────────────────────────────────────────────────────────────────────────────────
BUILT = {"state": "ok", "boxes": [{"tier": "lead", "sectors": [{"names": [{"symbol": "UPP"}]}]}],
         "not_placed": [{"symbol": "OLD"}], "fault_text": None}


def body(resp):
    return json.loads(resp.body)


@pytest.fixture
def blocks(monkeypatch):
    seen = []

    def fake(symbols=None, *a, **kw):
        seen.append(symbols)
        return {"state": "ok", "names": {}}
    monkeypatch.setattr(TN, "block", fake)
    return seen


def test_part_now_never_builds_the_boxes(monkeypatch, blocks):
    monkeypatch.setattr(TB, "build", lambda *a, **k: pytest.fail("the boxes were built"))
    assert body(run_route(API.chart_maps_luk_tier_boxes(part="now"))) == {"state": "ok", "now": {"state": "ok", "names": {}}}
    assert blocks == [None]


def test_the_default_body_is_the_boxes_plus_now_last_for_their_own_names(monkeypatch, blocks):
    monkeypatch.setattr(TB, "build", lambda: dict(BUILT))
    for resp in (run_route(API.chart_maps_luk_tier_boxes()), run_route(API.chart_maps_luk_tier_boxes(part="junk"))):
        out = body(resp)
        assert list(out)[-1] == "now" and {k: v for k, v in out.items() if k != "now"} == BUILT
    assert blocks == [["UPP", "OLD"], ["UPP", "OLD"]]


def test_boxes_without_rows_ask_for_the_saved_list(monkeypatch, blocks):
    monkeypatch.setattr(TB, "build", lambda: TB.unavailable("x"))
    assert body(run_route(API.chart_maps_luk_tier_boxes()))["now"]["state"] == "ok" and blocks == [None]


@pytest.fixture
def board(monkeypatch):
    built = {"tab": "luk", "tiles": [], "n": 1}
    monkeypatch.setattr(LT, "build", lambda *a, **k: dict(built))
    return built


def test_the_board_body_is_the_build_plus_tier_now(board, blocks):
    out = body(run_route(API.chart_maps_luk()))
    now = out.pop("tier_now")
    assert now == {"state": "ok", "names": {}} and blocks == [None]
    out.pop("daily_range", None)
    assert out == board


def test_negative_a_raising_block_leaves_both_bodies_as_they_were(monkeypatch, board):
    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(TN, "block", boom)
    monkeypatch.setattr(TB, "build", lambda: dict(BUILT))
    assert "tier_now" not in body(run_route(API.chart_maps_luk()))
    assert body(run_route(API.chart_maps_luk_tier_boxes())) == BUILT
    assert body(run_route(API.chart_maps_luk_tier_boxes(part="now"))) == {"state": "unavailable"}


def test_negative_switched_off_both_routes_are_byte_for_byte_the_build(monkeypatch, board):
    from fastapi.responses import JSONResponse
    monkeypatch.setattr(LC, "LUK_TIER_NOW_ON", False)
    monkeypatch.setattr(TN, "block", lambda *a, **k: pytest.fail("the block was built"))
    monkeypatch.setattr(TB, "build", lambda: dict(BUILT))
    assert run_route(API.chart_maps_luk_tier_boxes()).body == JSONResponse(_scrub(BUILT)).body
    assert run_route(API.chart_maps_luk()).body == JSONResponse(_scrub(board)).body
    assert body(run_route(API.chart_maps_luk_tier_boxes(part="now"))) == {"state": "off"}


def test_negative_boxes_off_stays_exactly_off(monkeypatch):
    monkeypatch.setattr(LC, "LUK_TIER_BOXES_ON", False)
    monkeypatch.setattr(TN, "block", lambda *a, **k: pytest.fail("the block was built"))
    for part in ("", "now"):
        assert body(run_route(API.chart_maps_luk_tier_boxes(part=part))) == {"state": "off"}


# ── 6 the finds ────────────────────────────────────────────────────────────────────────────────────────────────
class Cur(list):
    def sort(self, *a, **k):
        return self

    def limit(self, n):
        return self


class Coll:
    """One fake collection: `find` alone. Anything else (a write, a second kind of read) is an AttributeError."""

    def __init__(self, name, docs, log):
        self._name, self._docs, self._log = name, docs, log

    def find(self, q=None, proj=None):
        self._log.append((self._name, q, proj))
        return Cur(self._docs)


@pytest.fixture
def mongo(monkeypatch):
    log = []
    db = {LS.SCREENS: [{"_id": "2026-12-30", "leader": [{"symbol": "AAA"}, {"symbol": "BBB"}]}], LS.READS: [read()],
          TN.QUOTES: [quote()], "si_share_basis": [{"_id": "BBB", "splits": {"rows": [{"execution_date": "2026-12-30"}]}}]}
    monkeypatch.setattr(GS, "_coll", lambda name: Coll(name, db[name], log))
    return log


def test_the_whole_block_is_four_finds_and_three_when_the_names_are_given(mongo):
    out = TN.block(None, NOW, store=LS.LukStore())
    assert [c[0] for c in mongo] == [LS.SCREENS, LS.READS, TN.QUOTES, "si_share_basis"]
    assert list(out["names"]) == ["AAA", "BBB"] and out["state"] == "ok"
    assert out["names"]["AAA"]["stored"]["price"] == 10.5 and out["names"]["AAA"]["cached"]["price"] == 10.44
    assert (out["names"]["AAA"]["split_today"], out["names"]["BBB"]["split_today"]) == (False, True)
    assert mongo[1][1] == {"_id": {"$in": ["2026-12-30|AAA", "2026-12-30|BBB"]}} and "at" in mongo[1][2]
    assert "vwap" not in mongo[2][2] and "ts" not in mongo[2][2]
    del mongo[:]
    TN.block(["aaa", "AAA", "", None], NOW, store=LS.LukStore())
    assert [c[0] for c in mongo] == [LS.READS, TN.QUOTES, "si_share_basis"]


# ── 7 the session ──────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("now,want,nxt", [
    (datetime(2026, 12, 31, 1, 0, tzinfo=ET), date(2026, 12, 30), date(2026, 12, 31)),
    (datetime(2026, 12, 31, 3, 59, tzinfo=ET), date(2026, 12, 30), date(2026, 12, 31)),
    (datetime(2026, 12, 31, 4, 1, tzinfo=ET), date(2026, 12, 31), date(2027, 1, 4)),       # over a holiday and a weekend
    (datetime(2027, 1, 1, 12, 0, tzinfo=ET), date(2026, 12, 31), date(2027, 1, 4)),        # a holiday
    (datetime(2027, 1, 2, 12, 0, tzinfo=ET), date(2026, 12, 31), date(2027, 1, 4)),        # a Saturday
    (datetime(2026, 12, 24, 14, 0, tzinfo=ET), date(2026, 12, 24), date(2026, 12, 28))])   # a half day
def test_the_session_is_the_boards_own_and_the_next_one_skips_closed_days(now, want, nxt):
    out = go(now=now)
    assert out["session"] == LT.session_for(now)[0].isoformat() == want.isoformat()
    assert out["open_ms"] == ms(et("09:30", want)) and out["first_bar_ms"] == ms(et("09:35", want, 30))
    assert out["next_session_ms"] == ms(et(LC.LUK_PASS_OPEN_ET, nxt))
    assert LT.session_for(et(LC.LUK_PASS_OPEN_ET, nxt))[0] == nxt, "the moment the board itself moves on"


# ── 8, 9 and 12 the cached trade ───────────────────────────────────────────────────────────────────────────────
def test_a_live_trade_of_the_session_is_dated_by_its_own_time():
    n = one([], [quote()])
    assert n["cached"] == {"price": 10.44, "at_ms": ms(et("10:05", sec=40))}
    assert quote()["source"] == index_header.LIVE_SOURCE


@pytest.mark.parametrize("bad", [
    {"trade_ts": ms(NOW - timedelta(days=191))}, {"source": "finnhub_rest"}, {"source": "finnhub_ws"}, {"source": None},
    {"trade_ts": None}, {"trade_ts": 0}, {"trade_ts": True}, {"trade_ts": -5}, {"trade_ts": math.nan},
    {"trade_ts": ms(NOW) + 1}, {"trade_ts": ms(et("15:00", date(2026, 12, 29)))}, {"trade_ts": "x"},
    {"price": 0}, {"price": math.nan}, {"price": None}, {"price": True}, {"price": -1}, {"price": math.inf}])
def test_negative_a_print_that_cannot_be_dated_to_this_session_is_dropped(bad):
    assert one([], [quote(**bad)])["cached"] is None


def test_negative_a_missing_trade_time_key_is_dropped():
    q = quote()
    del q["trade_ts"]
    assert one([], [q])["cached"] is None


def test_negative_an_old_trade_under_a_brand_new_stamp_keeps_its_own_time():
    old = et("09:41")
    assert one([], [quote(at=old, ts=NOW.timestamp())])["cached"]["at_ms"] == ms(old)
    assert one([], [quote(at=et("15:59", date(2026, 12, 29)), ts=NOW.timestamp())])["cached"] is None


def test_negative_the_caches_own_average_never_reaches_the_answer():
    assert "77.77" not in json.dumps(go([read(b=[], at="10:06")], [quote()])) and "77.77" not in json.dumps(go([read()], [quote()]))


# ── 10 and 11 silence ──────────────────────────────────────────────────────────────────────────────────────────
MSTR = (date(2026, 12, 22), ["04:05"])
BB = (date(2026, 12, 29), ["08:00", "09:25"])


@pytest.mark.parametrize("shape,at,sec,want", [
    (MSTR, "04:06", 18, "read_early"), (BB, "09:26", 7, "read_early"), (MSTR, "09:35", 29, "read_early"),
    (BB, "09:35", 29, "read_early"), (MSTR, "09:35", 30, "no_bar"), (MSTR, "09:36", 0, "no_bar"), (BB, "09:36", 0, "no_bar"),
    (MSTR, None, 0, "unreadable"), (BB, None, 0, "unreadable")])
def test_negative_a_read_that_stopped_early_is_never_called_no_print(shape, at, sec, want):
    day, stamps = shape
    n = one([read(b=[bar(t, s="pre", day=day) for t in stamps], at=at, sec=sec, day=day)], now=et("17:00", day))
    assert (n["stored"], n["stored_why"], n["vwap"], n["vwap_why"]) == (None, want, None, want)
    assert (n["read_ms"] is None) == (at is None)


def test_a_dated_close_survives_a_missing_read_time():
    n = one([read(at=None)])
    assert n["stored"]["price"] == 10.5 and n["stored_why"] is None and n["read_ms"] is None


def test_negative_yesterdays_doc_and_no_doc_are_not_read():
    y = date(2026, 12, 29)
    for docs in ([], [read(b=bars(day=y), day=y)]):
        n = one(docs)
        assert (n["stored"], n["stored_why"], n["read_ms"], n["vwap_why"], n["plan"]) == (None, "not_read", None, "not_read", None)


# ── 13 and 14 faults ───────────────────────────────────────────────────────────────────────────────────────────
def boom(*a, **k):
    raise RuntimeError("down")


def test_negative_one_dead_find_leaves_the_rest():
    a = go([read()], [quote()], reads_fn=boom)
    n = a["names"]["AAA"]
    assert a["state"] == "ok" and n["stored_why"] == n["vwap_why"] == "unreadable" and n["cached"] is not None
    b = go([read()], [quote()], quotes_fn=boom)
    assert b["state"] == "ok" and b["names"]["AAA"]["cached"] is None and b["names"]["AAA"]["stored"] is not None
    c = go([read()], [quote()], splits_fn=boom)
    assert c["state"] == "ok" and c["names"]["AAA"]["split_today"] is None and c["names"]["AAA"]["stored"] is not None


def test_a_split_that_takes_effect_today_is_said_and_another_day_is_not():
    assert one([read()], splits={"AAA": [{"execution_date": "2026-12-30"}]})["split_today"] is True
    assert one([read()], splits={"AAA": [{"execution_date": "2026-12-29"}]})["split_today"] is False
    assert one([read()])["split_today"] is False


def test_negative_both_reads_dead_is_unavailable():
    out = go(reads_fn=boom, quotes_fn=boom)
    assert out["state"] == "unavailable" and out["fault_text"] == TN.FAULT_TEXT and tuple(out) == TN.KEYS


def test_negative_no_store_at_all_is_unavailable_and_never_raises(monkeypatch):
    monkeypatch.setattr(GS, "_coll", lambda name: None)
    out = TN.block(None, NOW, store=LS.LukStore())
    assert out["state"] == "unavailable" and out["fault_text"] == TN.NO_LIST_TEXT and out["names"] == {}
    assert TN.block(["AAA"], NOW, store=LS.LukStore())["state"] == "unavailable"
    assert go(syms=[])["state"] == "unavailable"


@pytest.mark.parametrize("target", ["session_for", "window", "_name"])
def test_negative_the_block_never_raises(monkeypatch, target):
    monkeypatch.setattr(LT if target == "session_for" else TN, target, boom)
    out = go([read()], [quote()])
    assert out["state"] == "unavailable" and tuple(out) == TN.KEYS and out["names"] == {}
    assert out["server_ms"] == ms(NOW) and out["stream_sec"] == bounce_room.STALE_PRINT_SEC


def test_negative_a_malformed_doc_harms_only_its_own_name():
    out = go([dict(read(), tile={"bars5": ["junk"]}), read("BBB")], syms=["AAA", "BBB"])
    assert out["names"]["AAA"]["stored_why"] == "unreadable" and out["names"]["BBB"]["stored"]["price"] == 10.5


def test_negative_a_year_without_a_holiday_table_is_unavailable():
    out = go([read()], now=datetime(2031, 3, 5, 12, 0, tzinfo=ET))
    assert out["state"] == "unavailable" and out["fault_text"] == TN.NO_CALENDAR_TEXT
    assert out["open_ms"] is out["close_ms"] is out["first_bar_ms"] is out["next_session_ms"] is None and out["names"] == {}
    assert go(now=datetime(2027, 12, 31, 12, 0, tzinfo=ET))["next_session_ms"] is None, "the next session is in 2028"


# ── 16 the source ──────────────────────────────────────────────────────────────────────────────────────────────
SRC = open(TN.__file__, encoding="utf-8").read()
WRITES = {"insert_one", "insert_many", "update_one", "update_many", "replace_one", "delete_one", "delete_many", "bulk_write",
          "find_one_and_update", "find_one_and_replace", "find_one_and_delete", "create_index", "drop", "upsert_read", "set_state"}
PROVIDER = {"bulk_snapshot", "load_prices", "load_intraday", "requests", "httpx", "urllib", "urlopen", "_live_snapshot",
            "fetch_frame", "registerSymbolInterest"}
TELLS = {"push", "notify", "send_push", "alpaca", "submit_order", "broker", "alerts"}
SOCKETS = {"live_feed", "live_hub", "websockets", "websocket"}
SESSION_RULE = {"is_market_day", "prev_market_day"}


def offences(src: str) -> set:
    """Every banned name used as an import, a call, an attribute or a bare name (docstrings and comments are not code)."""
    used = set()
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Import):
            used |= {p for a in n.names for p in a.name.split(".")}
        elif isinstance(n, ast.ImportFrom):
            used |= set((n.module or "").split(".")) | {a.name for a in n.names}
        elif isinstance(n, ast.Attribute):
            used.add(n.attr)
        elif isinstance(n, ast.Name):
            used.add(n.id)
    return used & (WRITES | PROVIDER | TELLS | SOCKETS | SESSION_RULE)


def test_the_module_writes_nothing_asks_nobody_and_tells_nobody():
    assert offences(SRC) == set()


@pytest.mark.parametrize("planted", [
    "c.update_one({}, {})", "import requests", "from sepa.prices import bulk_snapshot", "load_prices(['AAA'])",
    "from daytrading.data import load_intraday", "from push import hooks", "from trading import alpaca", "submit_order()",
    "from chart_maps import live_hub", "import websockets", "from catalysts.medical.reaction import is_market_day"])
def test_negative_the_guard_sees_a_planted_line(planted):
    assert offences(SRC + "\n" + planted + "\n")


def test_the_session_comes_from_the_board_and_the_undercut_switch_is_untouched():
    assert "LT.session_for(now)" in SRC and LC.LUK_UNDERCUT_ON is False
