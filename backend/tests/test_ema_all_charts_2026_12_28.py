"""EMA 9 / 21 / 50 on every chart: the backend's part (spec_all_charts §3.5, §3.6, §4 B, 2026-12-28).

Ajay, relayed: "EMA 9, EMA 21 and EMA 50 visible by DEFAULT on ALL charts in the strategy scans ... For charts with
absent/insufficient/misaligned bars, explicit not enough data instead of wrong daily/intraday line; avoid additional
provider pulls or per-ticker requests".

What must hold: a prior session is drawn from only when the stored 21 covers it and proves it; the three EMAs of a chart
start from the same first bar; `[]` = tried and not provable, no key = nobody tried; one bounded read, a missing day
remembered for a while; builders, stored docs, levels and SMAs do not move by a byte. Invented bars only, known answers
from a loop written here; sockets, providers and writes refused.
"""
from __future__ import annotations

import copy
import json
import math
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pandas as pd
import pytest

from chart_maps import api as API
from chart_maps import board as B
from chart_maps import card_charts as CC
from chart_maps import ema_last as EL
from chart_maps import ema_overlay as EO
from chart_maps import support as S
from chart_maps import tvc_bars as TVC
from chart_maps.gajjala import bars as GB
from chart_maps.gajjala import card_frames as CF
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import store as ST
from chart_maps.gajjala import tab as GT
from chart_maps.gajjala import variant as V
from chart_maps.gajjala.context import history_window
from chart_maps.gajjala_watch import api as WAPI
from chart_maps.gajjala_watch import payload as PL
from chart_maps.stockfessor import board as SBD
from common_watch.adapters import stockfessor as AS
from daytrading import data as DD
from sepa import prices
from supply_demand import demand_reentry as DR
from supply_demand import patterns as PAT
from supply_demand import timeframes as TF
from tests import test_common_watch_stockfessor as TS
from tests import test_gajjala_tab as TT
from tests.test_ema_overlay_2026_12_28 import (ET, SESSION, _refuse, _sealed, by_tone, close_to,  # noqa: F401
                                               engine, raw_day, walk_days)

TRIO = ("ema9", "ema21", "ema50")
PERIODS = dict(zip(TRIO, (9, 21, 50)))
AT = datetime(2026, 10, 13, 10, 31, tzinfo=ET)                      # test_gajjala_tab.NOW, the same clock


# ── the independent answer ───────────────────────────────────────────────────────────────────────────────────────
def loop_ema(closes, period):
    """The first close starts it, then alpha * close + (1 - alpha) * previous; the first `period - 1` values are blank."""
    alpha, out, prev = 2 / (period + 1), [], None
    for i, c in enumerate(closes):
        prev = c if prev is None else alpha * c + (1 - alpha) * prev
        out.append(prev if i >= period - 1 else None)
    return out


def drawn_trio(tile):
    """{tone: values} of what a page draws: `curves` plus the overlay. A tone in both is a double line."""
    cs = [c for c in (tile.get("curves") or []) if c["tone"] in TRIO] + list(tile.get(EO.KEY) or [])
    assert len({c["tone"] for c in cs}) == len(cs)
    return {c["tone"]: c for c in cs}


def printed(tile):
    """{tone: the number a chip prints}: the served `last`, else the line's own newest value (lib/ema.ts emaLastNumber)."""
    return {k: c["last"] if c.get("last") is not None else EL.last_number(c["values"]) for k, c in drawn_trio(tile).items()}


def expect(tile, f):
    """All three over the engine frame's closes (prior session + today), cut to today."""
    got = drawn_trio(tile)
    assert set(got) == set(TRIO)
    for tone, p in PERIODS.items():
        close_to(got[tone]["values"], loop_ema(f.c, p)[f.today.start:f.today.stop])


def dumps(x):
    return json.dumps(x, sort_keys=True, default=str)


class Reader:
    """`read_minutes`-shaped, any symbol: the prior days, minus `drop`; counts its calls."""

    def __init__(self, days, drop=(), dead=None):
        self.calls, self.dead = [], dead
        self.days = {k: v for k, v in days.items() if k != str(SESSION) and k not in drop}

    def __call__(self, symbols, days):
        self.calls.append((list(symbols), list(days)))
        if self.dead == "raises":
            raise RuntimeError("store down")
        if self.dead == "none":
            return None
        return {(s, d): self.days[d] for s in symbols for d in days if d in self.days}


@pytest.fixture(scope="module")
def gg():
    """One prior session and today, read at 10:31, as the 🚩 pass stores them."""
    fr, days = engine(walk_days(1), now=AT)
    tile = {}
    for tf, suf in (("5m", "5"), ("15m", "15")):
        p = GB.tile_payload(fr, tf)
        tile.update({f"bars{suf}": p["bars"], f"curves{suf}": p["curves"], f"vol_avg{suf}": p["vol_avg"]})
    p = GB.tile_prior_payload(fr, "5m", from_et=GC.RS_TILE_PRIOR_FROM_ET)
    tile.update(bars5_prior=p["bars"], curves5_prior=p["curves"], vol_avg5_prior=p["vol_avg"])
    assert len(p["bars"]) == GC.RS_TILE_PRIOR_BARS_MAX
    return SimpleNamespace(fr=fr, days=days, tile=tile)


# ── 1. GET /chart-maps/gajjala ───────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def route(monkeypatch, gg):
    """get(store, reader, **query) over the REAL tab build; `built` keeps what the build itself answered."""
    built, real = [], GT.build

    def build(*a, **k):
        out = real(*a, **k)
        built.append(dumps(out))
        return out
    monkeypatch.setattr(GT, "build", build)
    monkeypatch.setattr(GT, "_clock", lambda: TT.NOW)
    monkeypatch.setattr(B, "_live_snapshot", lambda tiles: {})
    monkeypatch.setattr(B, "attach_live_now", lambda *a, **k: None)

    def get(store, reader, **q):
        monkeypatch.setattr(ST, "default", lambda: store)
        monkeypatch.setattr(EO, "read_minutes", reader)
        kw = {"sub": "", "tf": "", "focus": "", "sort": "", "limit": 24, "span": "", "email": None, **q}
        return json.loads(TT.run_route(API.chart_maps_gajjala(**kw)).body)
    return SimpleNamespace(get=get, built=built)


def with_tiles(store, tile, *more):
    """The store with real tiles on every read doc, plus read docs for the names in `more`."""
    coll = store.coll(ST.READS)
    for sym in more:
        coll.docs[f"{SESSION.isoformat()}|{sym}"] = TT.read_doc(sym, {})
    for d in coll.docs.values():
        d["tile"] = copy.deepcopy(tile)
    return store


def stores(gg):
    after = [{**r, "symbol": s} for r, s in zip(TT.ROWS_AH, ("FORM", "STOP"))]        # listed names, with a read doc
    return {"premarket": lambda: with_tiles(TT._pm_store(), gg.tile, "BIGV", "BIGC"),
            "postmarket": lambda: with_tiles(TT._post_store(rows=after), gg.tile),
            "bull_flag": lambda: with_tiles(TT.ordering_store(), gg.tile)}


@pytest.mark.parametrize("tf", ["5m", "15m"])
@pytest.mark.parametrize("sub,names", [("premarket", {"BIGV", "BIGC"}), ("postmarket", {"FORM", "STOP"}),
                                       ("bull_flag", {"AAA", "BBB", "CCC"})])
def test_every_card_with_bars_has_the_three_from_one_prior_session(route, gg, sub, names, tf):
    store = stores(gg)[sub]()
    before, rd = dumps(store.coll(ST.READS).docs), Reader(gg.days)
    body = route.get(store, rd, sub=sub, tf=tf)
    drawn = [t for t in body["tiles"] if t["bars"]]
    assert names <= {t["symbol"] for t in drawn}
    if sub != "bull_flag":
        assert not any("tf" in t for t in drawn)                    # ☀️ / 🌙 tiles name no frame: the board's one is used
    for t in drawn:
        expect(t, gg.fr.frame(tf))
        assert [c["tone"] for c in t["curves"]] == ["ema9", "ema21"] and [c["tone"] for c in t[EO.KEY]] == ["ema50"]
    assert len(rd.calls) == 1 and rd.calls[0][1] == [str(d) for d in history_window(SESSION, 1)]
    for t in body["tiles"]:                                         # NEGATIVE: the build and the stored docs never carry it
        t.pop(EO.KEY, None)
    assert dumps(body) == route.built[-1] and dumps(store.coll(ST.READS).docs) == before


def test_a_tile_with_no_frame_on_an_unknown_board_frame_falls_back_to_the_primary(gg, monkeypatch):
    monkeypatch.setattr(EO, "read_minutes", Reader(gg.days))
    for board_tf in (None, "1d", "15m"):                            # the 15m guess is wrong here: the 21 proof refuses it
        t = {"symbol": "AAA", **GB.tile_payload(gg.fr, "5m")}
        API._gg_emas({"sub": "premarket", "tf": board_tf, "tiles": [t, None, {"symbol": "NOBARS", "bars": []}]})
        assert bool(t[EO.KEY]) is (board_tf != "15m")


@pytest.mark.parametrize("dead", ["raises", "none"])
def test_NEGATIVE_a_dead_store_serves_the_board_with_no_key(route, gg, dead):
    rd = Reader(gg.days, dead=dead)
    body = route.get(stores(gg)["premarket"](), rd, sub="premarket")
    assert dumps(body) == route.built[-1] and len(rd.calls) == 1 and not EO._MISSING


def test_NEGATIVE_a_fault_in_the_overlay_serves_the_board(route, gg, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(EO, "attach_minutes", boom)
    assert dumps(route.get(stores(gg)["bull_flag"](), Reader(gg.days), sub="bull_flag")) == route.built[-1]


def test_NEGATIVE_wrong_prior_bars_are_refused_by_the_proof(route, gg):
    days = {k: v.assign(close=v["close"] * 1.05) for k, v in gg.days.items()}
    body = route.get(stores(gg)["premarket"](), Reader(days), sub="premarket")
    assert all(t[EO.KEY] == [] for t in body["tiles"] if t["bars"])


def test_a_missing_prior_day_is_asked_for_once_and_again_after_the_hold(route, gg, monkeypatch):
    clock = {"t": 1000.0}
    monkeypatch.setattr(EO, "_clock", lambda: clock["t"])
    store, rd = stores(gg)["premarket"](), Reader({})
    for _ in range(5):                                              # five polls of the page
        body = route.get(store, rd, sub="premarket")
        assert all(t[EO.KEY] == [] for t in body["tiles"] if t["bars"])
        clock["t"] += (TVC.HIST_TTL_SEC - 1) / 5
    assert len(rd.calls) == 1
    clock["t"] = 1000.0 + TVC.HIST_TTL_SEC
    full = Reader(gg.days)                                          # the day has landed since
    for _ in range(3):
        body = route.get(store, full, sub="premarket")
        assert all(t[EO.KEY] for t in body["tiles"] if t["bars"])
    assert len(full.calls) == 1 and not EO._MISSING


def test_NEGATIVE_a_half_written_prior_day_is_held_for_the_ttl_only_then_read_again(gg, monkeypatch):
    """W5: its bars were kept for the life of the process, so the 50 could not come back without a restart."""
    clock, prev = {"t": 1000.0}, str(history_window(SESSION, 1)[0])
    monkeypatch.setattr(EO, "_clock", lambda: clock["t"])
    half, full = Reader({prev: gg.days[prev].iloc[:300]}), Reader(gg.days)

    def poll(rd):
        t = {"symbol": "AAA", **GB.tile_payload(gg.fr, "5m")}
        EO.attach_minutes([(t, "5m")], prior_sessions=1, reader=rd)
        return t
    assert poll(half)[EO.KEY] == [] and len(half.calls) == 1
    clock["t"] += TVC.HIST_TTL_SEC - 1
    assert poll(full)[EO.KEY] == [] and len(full.calls) == 0        # inside the hold: no find, and it is not extended
    clock["t"] += 1
    for _ in range(3):
        expect(poll(full), gg.fr.f5)
        clock["t"] += 2 * TVC.HIST_TTL_SEC
    assert len(full.calls) == 1 and not EO._MISSING                 # proved: kept, never asked for again


def test_NEGATIVE_a_day_that_stays_half_written_costs_one_find_a_hold(gg, monkeypatch):
    clock, prev = {"t": 1000.0}, str(history_window(SESSION, 1)[0])
    monkeypatch.setattr(EO, "_clock", lambda: clock["t"])
    rd = Reader({prev: gg.days[prev].iloc[:300]})
    for n in (1, 2, 3):
        for _ in range(4):
            t = {"symbol": "AAA", **GB.tile_payload(gg.fr, "5m")}
            assert EO.attach_minutes([(t, "5m")], prior_sessions=1, reader=rd) == 0 and t[EO.KEY] == []
            assert len(rd.calls) == n
        clock["t"] += TVC.HIST_TTL_SEC


def test_one_bad_tile_does_not_put_a_proved_day_on_hold(gg):
    good, bad = ({"symbol": "AAA", **copy.deepcopy(GB.tile_payload(gg.fr, "5m"))} for _ in range(2))
    c = next(c for c in bad["curves"] if c["tone"] == "ema21")
    c["values"] = [v if v is None else v * 1.05 for v in c["values"]]
    assert EO.attach_minutes([(bad, "5m"), (good, "5m")], prior_sessions=1, reader=Reader(gg.days)) == 1
    assert bad[EO.KEY] == [] and good[EO.KEY] and not EO._MISSING


def test_NEGATIVE_an_unreadable_day_is_neither_drawn_nor_remembered(gg, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(EO, "_prior_closes", boom)
    tile, rd = {"symbol": "AAA", **GB.tile_payload(gg.fr, "5m")}, Reader(gg.days)
    for n in (1, 2):
        assert EO.attach_minutes([(tile, "5m")], prior_sessions=1, reader=rd) == 0
        assert EO.KEY not in tile and len(rd.calls) == n and not EO._MISSING


# ── 2. 🎾 the wide tile ──────────────────────────────────────────────────────────────────────────────────────────
def wide(gg):
    t = GT._tile_frame({"tile": copy.deepcopy(gg.tile)}, "5m", wide=True)
    assert str(t["bars"][0]["t"])[:10] < SESSION.isoformat()
    return {"symbol": "AAA", **t}


def test_a_wide_tile_reads_each_prior_bar_once(gg):
    t, f = wide(gg), gg.fr.f5
    assert EO.attach_minutes([(t, "5m")], prior_sessions=1, reader=Reader(gg.days)) == 1
    lead = len(t["bars"]) - len(f.today)
    assert lead == GC.RS_TILE_PRIOR_BARS_MAX
    for tone, p in PERIODS.items():
        close_to(drawn_trio(t)[tone]["values"], loop_ema(f.c, p)[f.today.start - lead:f.today.stop])


def test_NEGATIVE_a_wide_tile_with_no_prior_session_or_more_tail_than_prior_bars(gg):
    prev = str(history_window(SESSION, 1)[0])
    t = wide(gg)
    assert EO.attach_minutes([(t, "5m")], prior_sessions=1, reader=Reader(gg.days, drop=(prev,))) == 0
    assert t[EO.KEY] == []
    EO._reset_for_tests()
    t = wide(gg)
    assert EO.attach_minutes([(t, "5m")], prior_sessions=1, reader=Reader({prev: gg.days[prev].tail(30)})) == 0
    assert t[EO.KEY] == []


# ── 3. the ⤢ view, and Stock Fessor's own bars ───────────────────────────────────────────────────────────────────
def sf_doc(gg):
    """His stored 5-minute tile, built by the pass with no prior session."""
    alone = GB.build_frames("AAA", SESSION, AT, None, gg.days[str(SESSION)], rules=(("5m", "5min"),))
    return {"_id": "x", "session": SESSION.isoformat(), "symbol": "AAA", "day1": "2026-10-12", "qualifies": True,
            "why": None, "run": {"o": 3.0, "h": 5.0, "l": 3.0, "c": 4.8, "run_pct": 60.0}, "facts": {"pdh": 5.0},
            "read": {"state": "push_failed", "level": 5.0}, "walks": {}, "tile": GB.tile_payload(alone, "5m"),
            "updated_at": TT.NOW}


def gajjala_frames(gg, monkeypatch, reader, kinds=None):
    """The ⤢ view through its route, off the stored read docs. `built` = the builder's own answer."""
    g5 = TT.read_doc("AAA", {})
    g5["tile"] = copy.deepcopy(gg.tile)
    one = GB.build_frames("AAA", SESSION, AT, gg.days[str(history_window(SESSION, 1)[0])], gg.days[str(SESSION)],
                          rules=(("1m", "1min"),))
    p = GB.tile_payload(one, "1m")
    s5, s1 = (SimpleNamespace(get_read=lambda *a, d=d: copy.deepcopy(d)) for d in (g5, None))

    def fetch(sym, session, now):
        return {"tf": "1m", "bars": p["bars"], "curves": p["curves"], "vol_avg": None}, {"at": AT}
    real, built = CF.build, []

    def build(sym, now, **k):
        out = real(sym, AT, stores=(s5, s1, None, fetch))
        for f in out["frames"]:
            f["source"]["kind"] = (kinds or {}).get(f["tf"], f["source"]["kind"])
        built.append(dumps(out))
        return out
    monkeypatch.setattr(EO, "read_minutes", reader)
    with monkeypatch.context() as m:
        m.setattr(CF, "build", build)
        body = json.loads(TT.run_route(API.gajjala_card_frames_get("AAA")).body)
    assert body["state"] == "ok"
    return body, built[-1], one


def test_the_card_view_has_the_three_on_every_frame_in_one_read(gg, monkeypatch):
    rd = Reader(gg.days)
    body, built, one = gajjala_frames(gg, monkeypatch, rd)
    assert [f["tf"] for f in body["frames"]] == ["15m", "5m", "1m"] and len(rd.calls) == 1
    for f in body["frames"]:
        expect(f["tile"], (one if f["tf"] == "1m" else gg.fr).frame(f["tf"]))
        f["tile"].pop(EO.KEY)
    assert dumps(body) == built                                     # NEGATIVE: CF.build itself is as before


def test_NEGATIVE_the_card_view_skips_a_frame_off_the_one_minute_pages_doc(gg, monkeypatch):
    body, _b, _one = gajjala_frames(gg, monkeypatch, Reader(gg.days), {"1m": V.GG1.key})
    assert [EO.KEY in f["tile"] for f in body["frames"]] == [True, True, False]


def sf_both(gg, monkeypatch, doc, reader):
    """(his tab's small card through the board route's own step, his Watch List row): the two places his tile is drawn."""
    monkeypatch.setattr(EO, "read_minutes", reader)
    monkeypatch.setattr(GT, "session_for", lambda now: (SESSION, True, True))
    card = SBD.card(doc, v=V.GG5)
    API._gg_emas({"sub": GC.STOCKFESSOR_SUB, "tf": "15m", "tiles": [card, None]})
    row = AS.chart("AAA", None, AT, TS.readers([doc]))
    assert row["state"] == "ok"
    return card, row["payload"]


@pytest.mark.parametrize("prior", ["good", "2x", "missing"])
def test_stock_fessor_draws_from_the_bars_his_stored_21_proves_and_no_others(gg, monkeypatch, prior):
    """His stored 21 covers today only. A prior day, right or wrong by 2x, is never read, so it can move no line."""
    prev = str(history_window(SESSION, 1)[0])
    held = {} if prior == "missing" else {prev: gg.days[prev].assign(close=gg.days[prev]["close"] * (2 if prior == "2x" else 1))}
    doc, rd = sf_doc(gg), Reader(held)
    before, stored = dumps(doc), SBD.card(sf_doc(gg), v=V.GG5)
    card, row = sf_both(gg, monkeypatch, doc, rd)
    assert dumps(card) == dumps(row) and rd.calls == [] and dumps(doc) == before      # tab == Watch List, no read
    closes = [b["c"] for b in card["bars"]]
    for tone, p in PERIODS.items():
        close_to(drawn_trio(card)[tone]["values"], loop_ema(closes, p))
    fifty = drawn_trio(card)["ema50"]
    assert fifty["values"][:49] == [None] * 49 and fifty["values"][49] is not None
    assert fifty["last"] == EL.number(loop_ema(closes, 50)[-1])
    warmed = loop_ema([c * (2 if prior == "2x" else 1) for c in gg.fr.f5.c[:gg.fr.f5.today.start]] + closes, 50)[-1]
    assert abs(fifty["last"] - warmed) > 1e-4                       # the case is real: the other number is a different one
    card.pop(EO.KEY)
    assert dumps(card) == dumps(stored)                             # his 9, 21 and blinker words as stored


def test_NEGATIVE_the_engine_refuses_a_prior_session_the_stored_21_does_not_cover(gg):
    """Asked for one prior session on a tile stored on none: the shared proof fails, good prior day or wrong."""
    prev = str(history_window(SESSION, 1)[0])
    for factor in (1, 2):
        EO._reset_for_tests()
        t = {"symbol": "AAA", **sf_doc(gg)["tile"]}
        rd = Reader({prev: gg.days[prev].assign(close=gg.days[prev]["close"] * factor)})
        assert EO.attach_minutes([(t, "5m")], prior_sessions=1, reader=rd) == 0 and len(rd.calls) == 1
        assert t[EO.KEY] == []


def test_NEGATIVE_stock_fessor_a_stored_21_that_does_not_match_todays_bars_draws_no_50(gg, monkeypatch):
    doc = sf_doc(gg)
    c21 = by_tone(doc["tile"]["curves"])["ema21"]
    c21["values"] = [None if v is None else v * 1.01 for v in c21["values"]]
    for t in sf_both(gg, monkeypatch, doc, Reader(gg.days)):
        assert t[EO.KEY] == [] and [c["tone"] for c in t["curves"]] == ["ema9", "ema21"]


# ── 4. 👀 the old Watch board ────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def watch(monkeypatch, gg):
    frames = {tf: {**GB.tile_payload(gg.fr, tf), "ema_tail": {"ema9": 1.0, "ema21": 1.0}} for tf in ("1m", "5m", "15m")}
    docs = {s: {"_id": s, "status": "loaded", "session": SESSION.isoformat(), "loaded_at": TT.NOW, "frames": frames}
            for s in ("AAA", "BBB", "NEW")}
    docs["NEW"] = None                                              # listed, not read yet
    built = []

    def build(now, only=None):
        out = {"state": "ok", "rows": [PL.row(s, d, session=SESSION.isoformat(), is_today=True, in_window=True, now=AT,
                                              claims=[]) for s, d in docs.items() if only is None or s in only]}
        built.append(dumps(out))
        return out
    monkeypatch.setattr(PL, "build", build)
    monkeypatch.setattr(WAPI, "_night_kick", lambda *a: None)
    return SimpleNamespace(docs=docs, built=built)


def test_the_old_watch_adds_the_50_to_the_built_rows_in_one_read(watch, gg, monkeypatch):
    before, rd = dumps(watch.docs), Reader(gg.days)
    monkeypatch.setattr(EO, "read_minutes", rd)
    body = json.loads(WAPI._body(AT, None)[0])
    assert [len(r["frames"]) for r in body["rows"]] == [3, 3, 0] and len(rd.calls) == 1
    for r in body["rows"]:
        for f in r["frames"]:
            expect(f["tile"], gg.fr.frame(f["tf"]))
            f["tile"].pop(EO.KEY)
    assert dumps(body) == dumps(json.loads(watch.built[-1])) and dumps(watch.docs) == before


def test_NEGATIVE_the_old_watch_with_a_dead_store_an_error_or_no_answer(watch, gg, monkeypatch):
    monkeypatch.setattr(EO, "read_minutes", Reader(gg.days, dead="raises"))
    assert dumps(json.loads(WAPI._body(AT, None)[0])) == dumps(json.loads(watch.built[-1]))
    for out in ({"state": "error"}, {"rows": None}, {"rows": [{"frames": None}]}, None):
        before = copy.deepcopy(out)
        WAPI._watch_emas(out)
        assert out == before


# ── 5. the memo ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_memo_holds_the_whole_family_and_the_missing_list_is_bounded_too(gg, monkeypatch):
    assert EO.MEMO_MAX >= 522 * 2 - 20                              # 174 names on 3 frames, and about as many for Luk
    monkeypatch.setattr(EO, "MEMO_MAX", 2)
    pairs = [({"symbol": s, **GB.tile_payload(gg.fr, "5m")}, "5m") for s in ("AAA", "BBB", "CCC")]
    assert EO.attach_minutes(pairs, prior_sessions=1, reader=Reader({})) == 0
    assert len(EO._MISSING) == 2 and not EO._MEMO


# ── 6. Support: the minutes already loaded warm all three ────────────────────────────────────────────────────────
INTRADAY = (TF.M1_TODAY, TF.M5_TODAY, TF.H24, TF.M15, TF.H1)
RULES = {TF.M1_TODAY: "1min", TF.M5_TODAY: "5min", TF.H24: "5min", TF.M15: "15min", TF.H1: "60min"}


def _wave(i):
    return 100 + 3 * math.sin(i / 37) + 1.5 * math.sin(i / 211) + i * 1e-5


def support_raw(tf):
    """Minutes on a formula for as many sessions as that frame's own load spans, today cut at 15:01."""
    spec = TF.tf_spec(tf)
    first = SESSION - timedelta(days=spec["days"] + 4)
    parts, i = [], 0
    for d in [x for x in history_window(SESSION, 60) if x >= first] + [SESSION]:
        start, end = ("04:00", "20:00") if spec.get("ext_hours") else ("09:30", "16:00")
        idx = pd.date_range(f"{d} {start}", f"{d} {end if d != SESSION else '15:01'}", freq="1min", inclusive="left",
                            tz="America/New_York")
        c = [_wave(i + k) for k in range(len(idx))]
        i += len(idx)
        mins = idx.hour * 60 + idx.minute
        parts.append(pd.DataFrame({"open": c, "high": [x + 0.02 for x in c], "low": [x - 0.02 for x in c], "close": c,
                                   "volume": 100.0, "session": ["premarket" if m < 570 else "rth" if m < 960 else
                                                                "afterhours" for m in mins]},
                                  index=idx.tz_convert("UTC").tz_localize(None)))
    return pd.concat(parts)


def daily_frame(n=300):
    c = [90 + 6 * math.sin(i / 9) for i in range(n)]
    return pd.DataFrame({"open": c, "high": [x + 1 for x in c], "low": [x - 1 for x in c], "close": c, "volume": 1e6},
                        index=pd.bdate_range("2025-08-01", periods=n))


@pytest.fixture
def support(monkeypatch):
    """`for_symbol` with the REAL timeframes module over `load_intraday_range`, counted."""
    loads = []
    monkeypatch.setattr(prices, "load_prices", lambda sym, *a, **k: daily_frame())
    monkeypatch.setattr(S, "_overlay_today", lambda p, closed, sym, **k: (closed, None, None, False))
    monkeypatch.setattr(TF, "live_state", lambda now=None: {"state": "rth", "refresh_sec": 30, "as_of": "frozen"})
    monkeypatch.setattr(PAT, "opening_range", lambda sym, minutes: None)     # its own small load, not this frame's

    def run(tf, raw="formula", window="6m"):
        loads.clear()
        raw = support_raw(tf) if isinstance(raw, str) else raw

        def load(sym, a, b, include_premarket=True, include_afterhours=False):
            loads.append((sym, include_premarket, include_afterhours))
            return raw
        monkeypatch.setattr(DD, "load_intraday_range", load)
        return S.for_symbol("ZZZZ", window, tf=tf)
    return SimpleNamespace(run=run, loads=loads)


def without_emas(out):
    out = copy.deepcopy(out)
    out["tile"].pop(EO.KEY, None)
    out["tile"]["curves"] = [c for c in out["tile"]["curves"] if c["tone"] not in TRIO]
    return dumps(out)


@pytest.mark.parametrize("window", ["6m", "1w"])
@pytest.mark.parametrize("tf", INTRADAY)
def test_support_all_three_start_from_the_first_minute_loaded(support, tf, window):
    out = support.run(tf, window=window)
    assert not out.get("error"), out.get("error")
    assert len(support.loads) == 1                                  # the one load this frame always made
    res = TF.resample_ohlcv(support_raw(tf), RULES[tf])
    stamps, closes = [S._intraday_stamp(ts) for ts in res.index], res["close"].tolist()
    at = {t: i for i, t in enumerate(stamps)}
    got = drawn_trio(out["tile"])
    assert set(got) == set(TRIO)
    for tone, p in PERIODS.items():
        want = loop_ema(closes, p)
        close_to(got[tone]["values"], [want[at[b["t"]]] for b in out["tile"]["bars"]])
    first = at[out["tile"]["bars"][0]["t"]]
    assert first > 0                                                # the case is real: earlier bars were loaded and cut


@pytest.mark.parametrize("tf", INTRADAY)
def test_NEGATIVE_support_levels_bands_lines_and_smas_do_not_move(support, monkeypatch, tf):
    out = support.run(tf)
    with monkeypatch.context() as m:                                # the call as it was before this work
        m.setattr(S, "_ema_minutes", lambda sym, key, live_raw: live_raw)
        m.setattr(S, "_warm_frame", lambda *a: None)
        m.setattr(S.EO, "attach", lambda *a, **k: None)
        base = support.run(tf)
    assert without_emas(out) == without_emas(base)
    a, b = (by_tone(x["tile"]["curves"]) for x in (out, base))
    assert a["sma20"] == b["sma20"] and a.get("sma200") == b.get("sma200") and set(a) == set(b)


@pytest.mark.parametrize("tf", INTRADAY)
def test_NEGATIVE_support_no_minutes_is_one_load_and_the_same_words(support, monkeypatch, tf):
    out = support.run(tf, raw=None)
    assert len(support.loads) == 1 and "no intraday bars" in out["error"]
    with monkeypatch.context() as m:
        m.setattr(S, "_ema_minutes", lambda sym, key, live_raw: live_raw)
        assert dumps(support.run(tf, raw=None)) == dumps(out)


@pytest.mark.parametrize("how", ["closes", "stamps", "raises"])
def test_NEGATIVE_support_warm_bars_that_are_not_the_drawn_ones_warm_nothing(support, monkeypatch, how):
    """One warmed beside one cold invents an early cross: all three fall back to the drawn frame together."""
    real = S._warm_frame

    def other(raw, key, bars):
        bad = raw.assign(close=raw["close"] + (0.01 if how == "closes" else 0))
        if how == "stamps":
            bad.index = bad.index + pd.Timedelta(minutes=5)
        return real(object() if how == "raises" else bad, key, bars)
    monkeypatch.setattr(S, "_warm_frame", other)
    out = support.run(TF.M15)
    got, closes = drawn_trio(out["tile"]), [b["c"] for b in out["tile"]["bars"]]
    for tone, p in PERIODS.items():
        want = loop_ema(closes, p)                                  # `c` is rounded to 4 places: hence the tolerance
        assert [v is None for v in got[tone]["values"]] == [v is None for v in want]
        assert got[tone]["values"][-1] == pytest.approx(want[-1], rel=1e-4)
        assert got[tone]["values"][p - 1] == pytest.approx(want[p - 1], rel=1e-4)


def test_NEGATIVE_support_a_failed_warm_nine_takes_the_21_and_50_back_with_it(support, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(S, "_warm_nine", boom)
    got = drawn_trio(support.run(TF.M15)["tile"])
    assert [next(i for i, v in enumerate(got[t]["values"]) if v is not None) for t in TRIO] == [8, 20, 49]


def et_days(raw):
    return raw.index.tz_localize("UTC").tz_convert("America/New_York").strftime("%Y-%m-%d")


def with_a_missing_day(tf, back):
    """`support_raw` where price steps 8% on the market day `back` sessions ago and stays there, without that day."""
    raw, gone = support_raw(tf), str(history_window(SESSION, back)[0])
    days = et_days(raw)
    for k in ("open", "high", "low", "close"):
        raw[k] = raw[k].where(days < gone, raw[k] * 1.08)
    assert (days == gone).any() and (days < gone).any()
    return raw[days != gone], gone


@pytest.mark.parametrize("back", [1, 2])
@pytest.mark.parametrize("tf", INTRADAY)
def test_NEGATIVE_support_draws_nothing_across_a_session_that_did_not_load(support, tf, back):
    """W2: all three start at the first bar after the missing day; a line with too few bars there is absent and said so."""
    raw, gone = with_a_missing_day(tf, back)
    out = support.run(tf, raw=raw)
    assert not out.get("error") and len(support.loads) == 1
    res = TF.resample_ohlcv(raw, RULES[tf])
    run = [(S._intraday_stamp(ts), c) for ts, c in zip(res.index, res["close"].tolist())
           if S._intraday_stamp(ts)[:10] > gone]
    got, bars, absent = drawn_trio(out["tile"]), out["tile"]["bars"], set()
    for tone, p in PERIODS.items():
        want = dict(zip([t for t, _c in run], loop_ema([c for _t, c in run], p)))
        cut = [want.get(b["t"]) for b in bars]                      # before the missing day: no value at all
        if any(v is not None for v in cut):
            close_to(got[tone]["values"], cut)
        else:
            absent.add(tone)
    assert set(got) == set(TRIO) - absent and EO.KEY in out["tile"]  # the key without the tone = the page's note
    if tf == TF.H1 and back == 1:
        assert absent == set(TRIO) and out["tile"][EO.KEY] == []    # six hourly bars today: not even a 9


@pytest.mark.parametrize("tf", [TF.M1_TODAY, TF.M5_TODAY, TF.H24])
def test_support_with_yesterday_missing_the_9_is_the_one_drawn_before_this_work(support, monkeypatch, tf):
    raw, _gone = with_a_missing_day(tf, 1)
    nine = by_tone(support.run(tf, raw=raw)["tile"]["curves"])["ema9"]["values"]
    monkeypatch.setattr(S, "_warm_nine", lambda *a: None)           # `_ma_curves` over the drawn bars, as at the base
    assert nine == by_tone(support.run(tf, raw=raw)["tile"]["curves"])["ema9"]["values"]


def test_NEGATIVE_support_a_weekend_or_a_holiday_is_not_a_missing_session():
    def frame(*days):
        idx = pd.DatetimeIndex([pd.Timestamp(f"{d} 15:00") for d in days])
        return pd.DataFrame({"close": 1.0}, index=idx)
    whole = frame("2026-12-23", "2026-12-24", "2026-12-28")         # 12-25 is a holiday, then a weekend
    assert len(S._unbroken(whole, intraday=True)) == 3
    assert len(S._unbroken(frame("2026-12-22", "2026-12-24", "2026-12-28"), intraday=True)) == 2
    assert S._unbroken(whole, intraday=False) is None


def test_NEGATIVE_support_no_calendar_means_the_newest_session_alone(monkeypatch):
    from catalysts.medical import reaction

    def boom(d):
        raise RuntimeError("x")
    monkeypatch.setattr(reaction, "prev_market_day", boom)
    idx = pd.DatetimeIndex(["2026-12-24 15:00", "2026-12-28 15:00", "2026-12-28 15:05"])
    assert len(S._unbroken(pd.DataFrame({"close": 1.0}, index=idx), intraday=True)) == 2


def test_support_a_name_with_too_few_bars_says_so(support):
    raw = support_raw(TF.M5_TODAY).iloc[-200:]                       # 40 five-minute bars in everything loaded
    out = support.run(TF.M5_TODAY, raw=raw)
    assert set(drawn_trio(out["tile"])) == {"ema9", "ema21"} and [c["tone"] for c in out["tile"][EO.KEY]] == ["ema21"]


def test_support_all_windows_draws_the_three_over_the_daily_frame(support):
    support.run(TF.M15)                                             # seams set
    out = S.for_symbol("ZZZZ", S.OVERLAY_KEY)
    assert not out.get("error"), out.get("error")
    closes, bars = daily_frame()["close"].tolist(), out["tile"]["bars"]
    for tone, p in PERIODS.items():
        close_to(drawn_trio(out["tile"])[tone]["values"], loop_ema(closes, p)[-len(bars):])


# ── 7. the zone map ──────────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def zone(monkeypatch):
    def run(df, with_series):
        monkeypatch.setattr(DR.prices, "load_prices", lambda s, period=None: df)
        monkeypatch.setattr(DR, "_session_venues", lambda s: None)
        return DR.analyze_symbol("ZZZZ", with_series)
    return run


@pytest.mark.parametrize("shape", ["index", "date column"])
def test_the_zone_map_has_the_three_over_the_whole_frame(zone, shape):
    df = daily_frame()
    given = df if shape == "index" else df.rename_axis("date").reset_index()
    rec = zone(given, True)
    assert rec and rec["series"] and len(rec["series"]) < len(df)
    assert [c["tone"] for c in rec[EO.KEY]] == list(TRIO)
    for c, p in zip(rec[EO.KEY], PERIODS.values()):
        want = loop_ema(df["close"].tolist(), p)
        close_to(c["values"], want[-len(rec["series"]):])
        assert c["last"] == EL.number(want[-1])


def test_NEGATIVE_the_scan_path_and_everything_else_on_the_record_are_unchanged(zone, monkeypatch):
    df = daily_frame()
    assert EO.KEY not in zone(df, False)
    got = zone(df, True)
    monkeypatch.setattr(DR, "_zone_emas", lambda rec, df: None)
    base = zone(df, True)
    got.pop(EO.KEY)
    assert EO.KEY not in base and dumps(got) == dumps(base)


def test_NEGATIVE_the_zone_map_with_no_dates_or_a_fault_has_no_key(monkeypatch):
    rec = {"series": [{"date": "1970-01-01"}, {"date": "1970-01-01"}]}
    DR._zone_emas(rec, daily_frame().reset_index(drop=True))
    assert EO.KEY not in rec
    rec = {"series": [{"date": "2026-01-05"}]}
    for df in (None, object()):
        DR._zone_emas(rec, df)
        assert EO.KEY not in rec


# ── 8. the SEPA list cards ───────────────────────────────────────────────────────────────────────────────────────
def test_the_sepa_cards_let_the_key_through_last():
    assert CC.TILE_KEYS == ("symbol", "bars", "bands", "lines", "curves", "markers", "vol_avg", "ema_overlay")


# ── 9. the 📅 runner chart ───────────────────────────────────────────────────────────────────────────────────────
def test_the_runner_chart_carries_its_frames_own_50(monkeypatch):
    from tests import test_gajjala_watch_runchart_2026_11_26 as TR
    RC = TR.RC
    held = []
    real = EO.from_closes
    monkeypatch.setattr(EO, "from_closes", lambda closes, start, stop, **k: held.append((list(closes), start, stop))
                        or real(closes, start, stop, **k))
    RC.reset()
    p = RC.build("BGLC", TR.NOW_CLOSED, tf="5m", **TR.kw())
    (c,), (closes, start, stop) = p[EO.KEY], held[-1]
    assert (c["tone"], c["label"]) == ("ema50", "50 EMA") and stop - start == len(p["bars"]) and start == p["seed"]["bars"]
    close_to(c["values"], loop_ema(closes, 50)[start:stop])
    assert [x["tone"] for x in p["curves"]][:2] == ["ema9", "ema21"]
    close_to(p["curves"][0]["values"], loop_ema(closes, 9)[start:stop])          # the same closes as its 9

    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(EO, "from_closes", boom)                    # NEGATIVE: a fault costs the line, never the chart
    RC.reset()
    bad = RC.build("BGLC", TR.NOW_CLOSED, tf="5m", **TR.kw())
    assert bad["state"] == "ok" and bad[EO.KEY] == [] and bad["bars"] == p["bars"]
    RC.reset()


def _run(days, tf="5m"):
    from tests import test_gajjala_watch_runchart_2026_11_26 as TR
    TR.RC.reset()
    try:
        return TR.RC.build("BGLC", TR.NOW_CLOSED, tf=tf, **TR.kw(TR.Loader(days))), TR
    finally:
        TR.RC.reset()


@pytest.mark.parametrize("tf", ["1m", "5m", "15m"])
@pytest.mark.parametrize("gone", [19, 20, 24])
@pytest.mark.parametrize("how", [None, "fail"])
def test_NEGATIVE_the_runner_chart_never_draws_a_50_across_a_day_with_no_bars(tf, gone, how):
    """The seed session is 11-18, the drawn ones 11-19 to 11-25: 11-19 is the hole right after the seed."""
    p, TR = _run({date(2026, 11, gone): how}, tf)
    assert p["state"] == "ok" and TR.D[gone].isoformat() not in [s["date"] for s in p["sessions"]]
    assert p[EO.KEY] == []                                          # tried, not drawn: the page says so
    whole, _TR = _run({}, tf)
    assert [c["tone"] for c in whole[EO.KEY]] == ["ema50"]          # NEGATIVE of the negative: no hole, drawn
    assert [c["tone"] for c in p["curves"]] == [c["tone"] for c in whole["curves"]]


def test_the_runner_chart_of_a_new_listing_starts_all_three_at_its_first_bar():
    """No day before 11-23: nothing is missing inside, so the line is drawn, late, from the first bar there is."""
    p, _TR = _run({date(2026, 11, d): None for d in (18, 19, 20)})
    lines = {**by_tone(p["curves"]), **by_tone(p[EO.KEY])}
    assert [next(i for i, v in enumerate(lines[t]["values"]) if v is not None) for t in TRIO] == [8, 20, 49]
    for t, n in PERIODS.items():
        close_to(lines[t]["values"], loop_ema([b["c"] for b in p["bars"]], n))
