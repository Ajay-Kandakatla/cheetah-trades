"""ATR9 / ADR9: every place the block is attached (spec 3.4, 2026-12-30). Real route functions over invented payloads.
The switch is off for the whole suite (tests/conftest.py): each test here turns it on, or a broken attach would pass."""
from __future__ import annotations

import ast
import asyncio
import copy
import json
import socket
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from chart_maps import api as API
from chart_maps import board as BB
from chart_maps import card_charts as CC
from chart_maps import support as SUP
from chart_maps.gajjala import card_frames as CF
from chart_maps.gajjala import tab as GT
from chart_maps.gajjala_watch import api as WA
from chart_maps.gajjala_watch import payload as PL
from chart_maps.luk import tab as LT
from common_watch import frames as FR
from common_watch.adapters import bnf as AB
from common_watch.adapters import gajjala as AG
from common_watch.adapters import luk as AL
from common_watch.adapters import patterns as AP
from sepa import daily_range as DR
from tests import test_common_watch_bnf as TB
from tests import test_common_watch_patterns as TP
from tests import test_ema_overlay_serve_2026_12_28 as TE
from tests import test_sst_live_unchanged as LIVE

BACKEND = Path(__file__).resolve().parents[1]
ET = ZoneInfo("America/New_York")
IMPORTERS = ["chart_maps/api.py", "chart_maps/gajjala_watch/api.py", "common_watch/adapters/bnf.py",
             "common_watch/adapters/gajjala.py", "common_watch/adapters/luk.py", "common_watch/adapters/patterns.py",
             "common_watch/frames.py", "daytrading/api.py", "main.py"]
BAR = {"t": "2026-12-17 10:00", "o": 1.0, "h": 2.0, "l": 1.0, "c": 1.5, "v": 9.0}


class Blocks:
    """`DR.blocks`-shaped: records its calls and answers one fixed block for each name."""

    def __init__(self, fail=False):
        self.calls, self.prints, self.fail = [], {}, fail

    def __call__(self, symbols, now=None, *, prints_fn=None, **kw):
        self.calls.append((list(symbols), now))
        if self.fail:
            raise RuntimeError("x")
        for s in symbols:
            self.prints[s] = prints_fn(s)
        return {s: {"state": "ok", "sym": s, "session": "2026-12-17", "rth": ["09:30", "16:00"]} for s in symbols}


@pytest.fixture(autouse=True)
def _sealed(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("no network here")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    DR.reset()
    yield
    DR.reset()


@pytest.fixture
def fake(monkeypatch):
    b = Blocks()
    monkeypatch.setattr(DR, "blocks", b)
    monkeypatch.setattr(DR, "DAILY_RANGE_ON", True)
    return b


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(BB, "attach_live_now", lambda *a, **k: {})
    app = FastAPI()
    app.include_router(API.router)
    return TestClient(app)


# ── one builder for each route of spec 3.4: () -> the body as served ─────────────────────────────────────────────
def _snapshots(monkeypatch, row=None):
    calls = []

    def snap(tiles):
        calls.append([t["symbol"] for t in tiles])
        return {} if row is None else {t["symbol"]: row for t in tiles}
    monkeypatch.setattr(BB, "_live_snapshot", snap)
    return calls


def watch(monkeypatch, client):
    out = {"state": "ok", "rows": [{"symbol": s, "frames": [{"tf": "5m", "tile": {"bars": [dict(BAR)]}}]} for s in ("AAA", "BBB")]}
    monkeypatch.setattr(PL, "build", lambda now, only=None: copy.deepcopy(out))
    monkeypatch.setattr(WA, "_watch_emas", lambda out: None)
    return json.loads(WA._body(datetime(2026, 12, 17, 11, 0, tzinfo=ET), ["AAA", "BBB"])[0])


def gg_board(monkeypatch, client):
    out = {"sub": "kiss_fly", "tf": "5m", "tiles": [{"symbol": "AAA", "bars": [dict(BAR)]}, {"symbol": "BBB", "bars": []}]}
    monkeypatch.setattr(GT, "build", lambda *a, **k: copy.deepcopy(out))
    _snapshots(monkeypatch)
    return client.get("/chart-maps/gajjala").json()


def gg_frames(monkeypatch, client):
    out = {"state": "ok", "symbol": "AAA", "frames": [{"tf": "5m", "tile": {"bars": [dict(BAR)]}, "source": None}]}
    monkeypatch.setattr(CF, "build", lambda *a, **k: copy.deepcopy(out))
    return client.get(f"{CF.API_BASE}/AAA").json()


def luk(monkeypatch, client):
    out = {"tiles": [{"symbol": "AAA", "bars": [dict(BAR)]}, {"symbol": "NOB", "bars": []}],
           "ended": {"tiles": [{"symbol": "BBB", "bars": [dict(BAR)]}]}}
    monkeypatch.setattr(LT, "build", lambda *a, **k: copy.deepcopy(out))
    _snapshots(monkeypatch)
    return client.get("/chart-maps/luk").json()


def cards(monkeypatch, client):
    out = {"bars": 252, "tiles": {"AAA": {"symbol": "AAA", "bars": [{**BAR, "t": "2026-12-16"}]}}, "missing": [], "failed": []}
    monkeypatch.setattr(CC, "compose", lambda syms: copy.deepcopy(out))
    return client.get("/chart-maps/card-charts", params={"symbols": "AAA"}).json()


def support(monkeypatch, client, row=None, timeframe="daily"):
    out = {"symbol": "AAA", "timeframe": timeframe, "tile": {"symbol": "AAA", "bars": [{**BAR, "t": "2026-12-16"}]}}
    monkeypatch.setattr(SUP, "for_symbol", lambda *a, **k: copy.deepcopy(out))
    for name in ("attach_enterable", "attach_band_structure", "attach_key_levels"):
        monkeypatch.setattr(BB, name, lambda *a, **k: None)
    monkeypatch.setattr(BB, "band_structure_coverage", lambda *a, **k: None)
    support.snaps = _snapshots(monkeypatch, row)
    return client.get("/chart-maps/support", params={"symbol": "AAA"}).json()


def run_async(coro):
    """On a loop of its own. `asyncio.run` would leave this thread with none, and older tests still ask for the current one."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


def price_bars(monkeypatch, client):
    """main.py's route, compiled out of the file (the host venv cannot import main.py whole)."""
    from fastapi import Query
    from starlette.responses import JSONResponse
    from sepa import prices
    df = pd.DataFrame({k: [2.0, 3.0] for k in ("open", "high", "low", "close")},
                      index=pd.to_datetime(["2026-12-15", "2026-12-16"])).assign(volume=1.0)
    monkeypatch.setattr(prices, "load_prices", lambda s: df)
    (fn,) = [n for n in ast.parse((BACKEND / "main.py").read_text(encoding="utf-8")).body
             if isinstance(n, ast.AsyncFunctionDef) and n.name == "sepa_price_bars"]
    fn.decorator_list = []
    ns = {"asyncio": asyncio, "JSONResponse": JSONResponse, "Query": Query}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), "main.py", "exec"), ns)
    return json.loads(run_async(ns["sepa_price_bars"]("aaa", days=20)).body)


def day_bars(monkeypatch, client):
    from daytrading import api as DA
    idx = pd.date_range("2026-12-17 14:30", periods=40, freq="min")
    df = pd.DataFrame({"open": 2.0, "high": 3.0, "low": 1.0, "close": 2.5, "volume": 10.0, "session": "rth"}, index=idx)
    monkeypatch.setattr(DA.data_mod, "load_intraday_range", lambda *a, **k: df)
    monkeypatch.setattr(DA, "relative_volume", lambda *a, **k: None)
    return json.loads(json.dumps(run_async(DA.get_bars("aaa", days=1, include_premarket=True, include_afterhours=False)),
                                 default=str))


ROUTES = {
    "watch": (watch, lambda b: {r["symbol"]: r for r in b["rows"]}, ["AAA", "BBB"]),
    "gg_board": (gg_board, lambda b: {t["symbol"]: t for t in b["tiles"]}, ["AAA", "BBB"]),
    "gg_frames": (gg_frames, lambda b: {"AAA": b}, ["AAA"]),
    "luk": (luk, lambda b: {t["symbol"]: t for t in b["tiles"] + b["ended"]["tiles"] if t["bars"]}, ["AAA", "BBB"]),
    "cards": (cards, lambda b: b["tiles"], ["AAA"]),
    "support": (support, lambda b: {"AAA": b}, ["AAA"]),
    "price_bars": (price_bars, lambda b: {"AAA": b}, ["AAA"]),
    "day_bars": (day_bars, lambda b: {"AAA": b}, ["AAA"]),
}
EACH = pytest.mark.parametrize("name", list(ROUTES))


def strip(x):
    if isinstance(x, dict):
        return {k: strip(v) for k, v in x.items() if k != DR.KEY}
    return [strip(v) for v in x] if isinstance(x, list) else x


@EACH
def test_the_route_serves_the_block_in_one_read(name, fake, monkeypatch, client):
    get, items, syms = ROUTES[name]
    got = items(get(monkeypatch, client))
    assert sorted(got) == syms and all(got[s][DR.KEY]["sym"] == s for s in syms)
    assert len(fake.calls) == 1 and sorted(fake.calls[0][0]) == syms


@EACH
def test_NEGATIVE_switch_off_and_a_fault_leave_the_body_as_it_was(name, monkeypatch, client):
    get = ROUTES[name][0]
    monkeypatch.setattr(DR, "blocks", lambda *a, **k: pytest.fail("the switch is off"))
    off = get(monkeypatch, client)
    assert DR.DAILY_RANGE_ON is False and DR.KEY not in json.dumps(off)
    monkeypatch.setattr(DR, "DAILY_RANGE_ON", True)
    good, bad = Blocks(), Blocks(fail=True)
    monkeypatch.setattr(DR, "blocks", bad)
    assert json.dumps(get(monkeypatch, client)) == json.dumps(off) and len(bad.calls) == 1
    monkeypatch.setattr(DR, "blocks", good)
    on = get(monkeypatch, client)
    assert on != off and json.dumps(strip(on)) == json.dumps(off)             # the block is added, nothing else moves


@EACH
def test_with_no_database_the_route_says_so(name, monkeypatch, client):
    monkeypatch.setattr(DR, "DAILY_RANGE_ON", True)
    got = ROUTES[name][1](ROUTES[name][0](monkeypatch, client))
    assert {v[DR.KEY]["code"] for v in got.values()} == {"store_down"}


def test_a_luk_card_without_bars_gets_no_block(fake, monkeypatch, client):
    assert [DR.KEY in t for t in luk(monkeypatch, client)["tiles"]] == [True, False]


# ── the Support chart: today's range off the row it already holds ────────────────────────────────────────────────
def test_support_serves_the_live_rows_range_with_no_second_snapshot(fake, monkeypatch, client):
    monkeypatch.setattr(DR, "_wall", lambda: datetime(2026, 12, 17, 14, 5, tzinfo=ET))
    row = {"price": 12.9, "high": 13.1, "low": 12.6,
           "last_trade_ts_ms": datetime(2026, 12, 17, 14, 4, tzinfo=ET).timestamp() * 1000}
    b = support(monkeypatch, client, row)[DR.KEY]
    assert (b["day"], b["day_state"]) == ({"hi": 13.1, "lo": 12.6, "last": 12.9, "from": "09:30", "to": "14:05"}, "served")
    assert support.snaps == [["AAA"]]


def test_NEGATIVE_support_without_a_live_row_says_unread(fake, monkeypatch, client):
    b = support(monkeypatch, client)[DR.KEY]
    assert (b["day"], b["day_state"]) == (None, "unread")


def test_NEGATIVE_no_other_surface_serves_a_range(fake, monkeypatch, client):
    for name in set(ROUTES) - {"support"}:
        assert "day_state" not in json.dumps(ROUTES[name][0](monkeypatch, client)), name


# ── the prices a waiting split may use ───────────────────────────────────────────────────────────────────────────
def test_the_payloads_own_closes_are_offered_and_nothing_else(fake, monkeypatch, client):
    for name in ("watch", "gg_board", "gg_frames", "luk"):
        fake.prints.clear()
        ROUTES[name][0](monkeypatch, client)
        assert fake.prints["AAA"] == [("2026-12-17", 1.5)], name
    day_bars(monkeypatch, client)
    assert fake.prints["AAA"][0] == ("2026-12-17", 2.5)                       # a UTC start stamp, read as its ET day
    support(monkeypatch, client)
    assert fake.prints["AAA"] == [("2026-12-16", 1.5)]


def test_NEGATIVE_a_weekly_bars_friday_stamp_proves_no_price(fake, monkeypatch, client):
    support(monkeypatch, client, timeframe="weekly")
    assert fake.prints["AAA"] == []


# ── Common Watch: the handed reader is the only one ──────────────────────────────────────────────────────────────
def _bnf(ranges):
    rd = TB.rd(TB.entry([TB.row()]))
    rd.__dict__.update(ranges)
    return AB.chart("AAA", None, TB.SAT, rd), TB.SAT


def _patterns(ranges):
    rd = TP.rd([TP.pat()])
    rd.__dict__.update(ranges)
    return AP.chart("AAA", "double_bottom", TP.SAT, rd), TP.SAT


def _gajjala(ranges):
    held = TE.gg_payload(TE.ALL_GG)
    rd = TE.TG.readers()
    rd.frames = lambda sym, now: held
    rd.__dict__.update(ranges)
    got = AG.chart("AAAA", "kiss_fly", TE.TG.NOW, rd)
    assert DR.KEY not in held                                                 # the frames handed in are not written to
    return got, TE.TG.NOW


def _luk(ranges):
    rd = TE.TL.readers(docs=[TE.TL.read_doc(tile=TE.stored5(TE.LUK_FR))])
    rd.__dict__.update(ranges)
    return AL.chart("DDDD", "opening_range_high", TE.TL.NOW, rd), TE.TL.NOW


ADAPTERS = pytest.mark.parametrize("chart", [_bnf, _patterns, _gajjala, _luk])


@ADAPTERS
def test_common_watch_asks_only_the_reader_it_was_handed(chart, monkeypatch):
    monkeypatch.setattr(DR, "DAILY_RANGE_ON", True)
    monkeypatch.setattr(DR, "blocks", lambda *a, **k: pytest.fail("not the handed reader"))
    b = Blocks()
    c, now = chart({"ranges": b})
    assert c["state"] == "ok" and c["payload"][DR.KEY]["state"] == "ok"
    assert len(b.calls) == 1 and b.calls[0][1] == now and "day_state" not in c["payload"][DR.KEY]


@ADAPTERS
@pytest.mark.parametrize("ranges", [{}, {"ranges": None}])
def test_NEGATIVE_a_reader_without_ranges_is_no_read_and_no_key(chart, ranges, monkeypatch):
    monkeypatch.setattr(DR, "DAILY_RANGE_ON", True)
    monkeypatch.setattr(DR, "blocks", lambda *a, **k: pytest.fail("no read"))
    c, _now = chart(ranges)
    assert c["state"] == "ok" and DR.KEY not in c["payload"]


@ADAPTERS
def test_NEGATIVE_a_reader_that_fails_leaves_the_chart_as_it_was(chart, monkeypatch):
    monkeypatch.setattr(DR, "DAILY_RANGE_ON", True)
    bad = Blocks(fail=True)
    assert chart({"ranges": bad})[0] == chart({})[0] and len(bad.calls) == 1


def test_the_default_readers_carry_it_and_the_daily_tile_defaults_to_none(monkeypatch):
    for mod in (AB, AP, AG, AL):
        assert mod.default_readers().ranges is DR.blocks
    import inspect
    p = list(inspect.signature(FR.daily_tile).parameters.values())[-1]
    assert (p.name, p.default) == ("ranges_fn", None)


# ── attach: many rows, never a raise ─────────────────────────────────────────────────────────────────────────────
def test_rows_of_one_name_share_the_read_and_not_the_dict(fake):
    rows = [{"symbol": "aaa"}, {"symbol": "AAA"}, {"symbol": None}, "junk", None, {"x": 1}]
    assert DR.attach_rows(rows) == 2 and len(fake.calls) == 1 and fake.calls[0][0] == ["AAA"]
    assert rows[0][DR.KEY] == rows[1][DR.KEY] and rows[0][DR.KEY] is not rows[1][DR.KEY] and rows[5] == {"x": 1}


def test_NEGATIVE_nothing_to_attach_makes_no_read_and_no_raise(fake):
    assert DR.attach_rows([]) == DR.attach_rows(None) == DR.attach_rows(7) == 0
    assert DR.attach_tiles({}) == DR.attach_tiles(None) == DR.attach_tiles({"AAA": None}) == 0
    assert DR.attach_payload(None) == DR.attach_payload({}) == DR.attach_payload({"symbol": ""}) == 0
    assert fake.calls == []


def test_a_waiting_split_is_settled_by_the_payload_itself(monkeypatch):
    from tests import test_daily_range_2026_12_30 as T
    monkeypatch.setattr(DR, "DAILY_RANGE_ON", True)
    st, now = T.Store({"AAA": T.meta()}, {"AAA": T.split("2026-12-17")}), T.et(2026, 12, 17, 10, 5)
    kw = dict(bars_fn=st.bars, records_fn=st.records, clock=lambda: now)
    row = {"symbol": "AAA", "frames": [{"tile": {"bars": [{**BAR, "c": 12.9}]}}]}
    empty = {"symbol": "AAA", "frames": [{"tile": {"bars": []}}, None, {"tile": None}]}
    DR.attach_rows([row], now, **kw)
    DR.attach_rows([empty], now, **kw)
    assert row[DR.KEY]["state"] == "ok" and empty[DR.KEY]["code"] == "split_unproven" and len(st.bars_calls) == 1


# ── who may import it, and the older pins ────────────────────────────────────────────────────────────────────────
def test_only_the_nine_files_import_it():
    hits = []
    for p in BACKEND.rglob("*.py"):
        rel = p.relative_to(BACKEND).as_posix()
        if rel.split("/")[0] in ("tests", ".venv") or rel == "sepa/daily_range.py":
            continue
        src = p.read_text(encoding="utf-8", errors="ignore")
        if "daily_range" in src and any(
                (isinstance(n, ast.ImportFrom) and ((n.module or "").endswith("daily_range")
                                                    or any(a.name == "daily_range" for a in n.names)))
                or (isinstance(n, ast.Import) and any(a.name.endswith(".daily_range") for a in n.names))
                for n in ast.walk(ast.parse(src))):
            hits.append(rel)
    assert sorted(hits) == IMPORTERS


def test_the_short_term_import_offenders_are_the_two_known_ones_and_no_third():
    bad = [str(p.relative_to(BACKEND)) for p in LIVE._live_sources()
           if LIVE._imports_short_term(p.read_text(errors="replace"))]
    assert sorted(bad) == ["chart_maps/ema_reads.py", "chart_maps/luk/tier_boxes.py"]


SEALED = {
    "test_ema_overlay_serve_2026_12_28.py": (
        "test_NEGATIVE_the_board_build_itself_never_carries_the_key", "test_NEGATIVE_an_overlay_fault_serves_the_board_as_before"),
    "test_gajjala_card_frames_vprofile_2026_12_15.py": ("test_route_serves_vprofile_json_clean",),
}
ASSERTS = ("assert without(body) == route.built[-1]", "assert body == route.built[-1] and body[\"fault\"] is False",
           "assert list(body)[-1] == \"vprofile\"")


def test_the_five_sealed_tests_still_assert_their_own_payloads():
    """The conftest switch is why they pass: their files know nothing of the block and still compare whole bodies."""
    text = {f: (BACKEND / "tests" / f).read_text(encoding="utf-8") for f in SEALED}
    for f, names in SEALED.items():
        assert "daily_range" not in text[f] and all(f"def {n}(" in text[f] for n in names)
    assert all(any(a in t for t in text.values()) for a in ASSERTS)


def test_the_suite_switch_is_off_here_and_lives_in_its_own_fixture():
    assert DR.DAILY_RANGE_ON is False
    tree = ast.parse((BACKEND / "tests" / "conftest.py").read_text(encoding="utf-8"))
    fns = [n.name for n in tree.body if isinstance(n, ast.FunctionDef) and "DAILY_RANGE_ON" in ast.dump(n)]
    assert fns == ["_daily_range_off"]
