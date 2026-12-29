"""EMA 9 / 21 / 50 overlay — where the backend serves it (spec ema-overlay §4 E, 2026-12-28).

Ajay: "clustering 9ema, 21 ema and 50 ema ... Can you add all three of these please in my charts". What must hold here:
the key is on the Luk route, the Luk card frames and the Common Watch charts, and NOWHERE upstream of them (the board
build, the stored docs, the MCP answers); `curves` keeps its two averages; the one minute read goes through the seam the
surface was handed; a fault leaves the chart as it was. Invented bars; sockets, providers and writes refused.
"""
from __future__ import annotations

import copy
import json
from datetime import datetime
from types import SimpleNamespace

import pandas as pd
import pytest

from chart_maps import bnf_dip as BD
from chart_maps import ema_last as EL
from chart_maps import ema_overlay as EO
from chart_maps.gajjala import bars as GB
from chart_maps.gajjala import store as GS
from chart_maps.gajjala import variant as GV
from chart_maps.gajjala.context import history_window
from chart_maps.luk import bars as LB
from chart_maps.luk import card_frames as LCF
from chart_maps.luk import constants as LC
from chart_maps.luk import store as LS
from chart_maps.luk import tab as LT
from common_watch import frames as FR
from common_watch.adapters import gajjala as AG
from common_watch.adapters import luk as AL
from common_watch.adapters import stockfessor as AS
from daytrading import data as DD
from tests import test_common_watch_gajjala as TG
from tests import test_common_watch_luk as TL
from tests import test_common_watch_stockfessor as TS
from tests import test_luk_card_frames_2026_12_23 as TC
from tests import test_luk_tab as LTT
from tests.test_common_watch_frames import SAT, bars as daily_bars
from tests.test_ema_overlay_2026_12_28 import ET, _refuse, _sealed, by_tone, close_to, full_ema, raw_day  # noqa: F401

GG, LUK_N = EO.GG_PRIOR_SESSIONS, LC.LUK_HOURLY_SESSIONS


# ── invented minutes and the tiles the passes store from them ────────────────────────────────────────────────────
def minutes(session, prior):
    """{iso: raw day}: `prior` sessions and today, every one opening higher than the last (a gapped series)."""
    days = history_window(session, prior) + [session]
    return {str(d): raw_day(d, i, 20.0 + i) for i, d in enumerate(days)}


def frames_of(days, session, now, *, luk=False):
    prior = [df for iso, df in days.items() if iso != str(session)]
    if luk:
        return LB.build("AAA", session, now, prior, days[str(session)])
    return GB.build_frames("AAA", session, now, pd.concat(prior) if prior else None, days[str(session)],
                           rules=tuple((tf, GB.RULE_OF[tf]) for tf in ("1m", "5m", "15m")))


def stored5(fr):
    p = GB.tile_payload(fr, "5m")
    return {"bars5": p["bars"], "curves5": p["curves"], "vol_avg5": p["vol_avg"]}


def want_50(f, start=None, stop=None):
    return full_ema(f.c, 50)[f.today.start if start is None else start:f.today.stop if stop is None else stop]


class Minutes:
    """`EO.read_minutes`-shaped: records every call; `fail` raises."""

    def __init__(self, days, session, fail=False):
        self.calls, self.fail = [], fail
        self.days = {k: v for k, v in days.items() if k != str(session)}

    def __call__(self, symbols, days):
        self.calls.append((list(symbols), list(days)))
        if self.fail:
            raise RuntimeError("store down")
        return {(s, d): self.days[d] for s in symbols for d in days if d in self.days}


def keys_of(x):
    if isinstance(x, dict):
        for k, v in x.items():
            yield k
            yield from keys_of(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from keys_of(v)


def plain(x):
    return json.loads(json.dumps(x, default=str))


def without(x):
    """A deep copy with the overlay keys taken out."""
    if isinstance(x, dict):
        return {k: without(v) for k, v in x.items() if k != EO.KEY}
    return [without(v) for v in x] if isinstance(x, list) else x


@pytest.fixture(scope="module")
def luk_day():
    """Luk's 2026-11-03 (the tab fixture's session): ten prior sessions and today, read at 15:00."""
    days = minutes(LTT.S, LUK_N)
    return days, frames_of(days, LTT.S, datetime(2026, 11, 3, 15, 0, tzinfo=ET), luk=True)


# ── 1. GET /chart-maps/luk ───────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def route(monkeypatch, luk_day):
    """get(reader, **params) over the REAL tab build and a store whose reads hold real 5-minute tiles."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from chart_maps import api as API
    from chart_maps import board as BB
    days, fr = luk_day
    st = LTT.fixture_store()
    reads = st.coll(GS.READS).docs
    for d in reads.values():
        d["tile"] = copy.deepcopy(stored5(fr))
    real = LT.build
    built = []

    def build(sub, **k):
        out = real(sub, now=LTT.NOW, store=st, **k)
        built.append(plain(out))
        return out
    monkeypatch.setattr(LT, "build", build)
    monkeypatch.setattr(BB, "_live_snapshot", lambda tiles: {})
    monkeypatch.setattr(BB, "attach_live_now", lambda *a, **k: {})
    app = FastAPI()
    app.include_router(API.router)
    client = TestClient(app)

    def get(reader, **params):
        monkeypatch.setattr(EO, "read_minutes", reader)
        r = client.get("/chart-maps/luk", params=params)
        assert r.status_code == 200
        return r.json()
    return SimpleNamespace(get=get, built=built, reads=reads, reader=lambda **k: Minutes(days, LTT.S, **k), fr=fr)


def test_the_luk_route_adds_the_5_min_50_to_every_card_with_bars(route):
    before = copy.deepcopy(route.reads)
    rd = route.reader()
    body = route.get(rd, sub="pullback_reversal")
    assert len(body["tiles"]) >= 2
    for t in body["tiles"]:
        (c,) = t[EO.KEY]
        assert (c["tone"], c["label"]) == ("ema50", "5-min 50 EMA") and len(c["values"]) == len(t["bars"])
        close_to(c["values"], want_50(route.fr.by["5m"]))
        assert [x["tone"] for x in t["curves"]] == [x["tone"] for x in t["curves5"]] == ["ema9", "ema21"]
    assert len(rd.calls) == 1 and rd.calls[0][1] == [str(d) for d in history_window(LTT.S, LUK_N)]
    assert rd.calls[0][0] == sorted({t["symbol"] for t in body["tiles"]})
    assert route.reads == before                                   # nothing reached the stored docs


def test_the_ended_cards_get_it_too_in_the_same_one_read(route):
    rd = route.reader()
    body = route.get(rd, sub="opening_range_high")
    ended = (body["ended"] or {})["tiles"]
    assert ended and all(by_tone(t[EO.KEY]).keys() == {"ema50"} for t in ended)
    assert len(rd.calls) == 1


def test_NEGATIVE_the_board_build_itself_never_carries_the_key(route):
    body = route.get(route.reader(), sub="pullback_reversal")
    assert EO.KEY in set(keys_of(body)) and EO.KEY not in set(keys_of(route.built[-1]))
    assert without(body) == route.built[-1]                        # the answer is the build plus the key, nothing else


@pytest.mark.parametrize("fault", ["reader", "attach", "labels"])
def test_NEGATIVE_an_overlay_fault_serves_the_board_as_before(route, monkeypatch, fault):
    def boom(*a, **k):
        raise RuntimeError("x")
    rd = route.reader(fail=fault == "reader")
    if fault == "attach":
        monkeypatch.setattr(EO, "attach_minutes", boom)
    elif fault == "labels":
        monkeypatch.setattr(LCF, "ema_labels", boom)
    body = route.get(rd, sub="pullback_reversal")
    assert body == route.built[-1] and body["fault"] is False and body["tiles"]
    assert len(rd.calls) == (1 if fault == "reader" else 0)


def test_NEGATIVE_a_tile_without_bars_or_a_sub_without_tiles_reads_nothing(route):
    rd = route.reader()
    for sub in ("shorts", "playbook", "potent"):
        assert EO.KEY not in set(keys_of(route.get(rd, sub=sub)))
    for d in route.reads.values():
        d["tile"] = {"bars5": [], "curves5": [], "vol_avg5": None}
    assert route.get(rd, sub="pullback_reversal")["tiles"] and rd.calls == []


# ── 2. the Luk card's other frames ───────────────────────────────────────────────────────────────────────────────
def test_one_min_and_hourly_50_are_the_frames_own_and_daily_has_no_key():
    F = TC._F()
    out = TC._build()
    f1, f60 = F.by["1m"], F.by["60m"]
    (c1,), (c60,) = (TC._frame(out, tf)["tile"][EO.KEY] for tf in ("1m", "60m"))
    assert (c1["tone"], c1["label"], c60["tone"], c60["label"]) == ("ema50", "1-min 50 EMA", "ema50", "hourly 50 EMA")
    close_to(c1["values"], want_50(f1))
    close_to(c60["values"], want_50(f60, 0, len(f60)))
    assert c60["values"][:49] == [None] * 49 and c60["values"][49] is not None
    for tf, c in (("1m", c1), ("60m", c60)):
        t = TC._frame(out, tf)["tile"]
        assert len(c["values"]) == len(t["bars"]) and [x["tone"] for x in t["curves"]] == ["ema9", "ema21"]
    # the number to print is that frame's own, never another frame's
    assert (c1["last"], c60["last"]) == (EL.number(want_50(f1)[-1]), EL.number(want_50(f60, 0, len(f60))[-1]))
    assert c1["last"] != c60["last"]
    daily = TC._frame(out, "1d")["tile"]
    assert EO.KEY not in daily and [x["tone"] for x in daily["curves"]] == ["ema9", "ema21", "ema50", "ema150"]


def test_the_frames_load_no_extra_minute_and_never_ask_the_overlay_reader(monkeypatch):
    with monkeypatch.context() as m:
        m.setattr(LCF, "_with_50", lambda block, *a: block)
        ld0 = TC._load_day()
        plain_out = TC._build(load_day=ld0)
    monkeypatch.setattr(EO, "read_minutes", _refuse)
    ld = TC._load_day()
    out = TC._build(load_day=ld)
    assert [c[0] for c in ld.calls] == [c[0] for c in ld0.calls] and len(ld.calls) == LUK_N + 1
    assert without(plain(out)) == plain(plain_out)                 # the other keys are byte-same


def test_NEGATIVE_a_short_hourly_frame_has_no_key_and_a_fault_keeps_the_frame(monkeypatch):
    first = history_window(TC.S, LUK_N)[5]
    short = TC.Spy(lambda sym, day, **k: None if day < first else TC.raw_day(day))
    out = TC._build(tfs="60m,1m", load_day=short)
    f60 = TC._frame(out, "60m")["tile"]
    assert 21 <= len(f60["bars"]) < 50 and EO.KEY not in f60 and len(f60["curves"]) == 2
    assert EO.KEY in TC._frame(out, "1m")["tile"]

    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(EO, "from_closes", boom)
    bad = TC._build(tfs="60m,1m")
    assert bad["state"] == "ok"
    for f in bad["frames"]:
        assert f["tile"]["bars"] and len(f["tile"]["curves"]) == 2 and EO.KEY not in f["tile"]


# ── 3. Common Watch: Gajjala ─────────────────────────────────────────────────────────────────────────────────────
GG_DAYS = minutes(TG.MON, GG)
GG_FR = frames_of(GG_DAYS, TG.MON, TG.NOW)


def gg_payload(kinds):
    """`card_frames.build`'s shape: {tf: the kind of doc the frame came from}."""
    return {"state": "ok", "symbol": "AAAA", "text": None, "levels": None, "vprofile": None, "frames": [
        {"tf": tf, "source": {"kind": kind, "at": None},
         "tile": {"symbol": "AAAA", "bands": [], "lines": [], "markers": [], **GB.tile_payload(GG_FR, tf)}}
        for tf, kind in kinds.items()]}


ALL_GG = {"15m": GV.GG5.key, "5m": GV.GG5.key, "1m": "watch"}


def gg_chart(reader=None, kinds=ALL_GG):
    held = gg_payload(kinds)
    snap = plain(held)
    rd = TG.readers()
    rd.frames = lambda sym, now: held
    if reader is not None:
        rd.minutes = reader
    got = AG.chart("AAAA", "kiss_fly", TG.NOW, rd)
    assert plain(held) == snap                                     # the frames handed in are not written to
    return got


def test_gajjala_the_handed_reader_is_the_only_one_and_its_50_is_on_each_frame():
    rd = Minutes(GG_DAYS, TG.MON)                                  # `_sealed` refuses every other minute seam
    c = gg_chart(rd)
    assert c["state"] == "ok" and len(rd.calls) == 1
    assert rd.calls[0] == (["AAAA"], [str(d) for d in history_window(TG.MON, GG)])
    for f in c["payload"]["frames"]:
        (cv,) = f["tile"][EO.KEY]
        assert (cv["tone"], cv["label"]) == ("ema50", "50 EMA")
        close_to(cv["values"], want_50(GG_FR.frame(f["tf"])))
        assert [x["tone"] for x in f["tile"]["curves"]] == ["ema9", "ema21"]


def test_NEGATIVE_gajjala_a_frame_off_the_one_minute_doc_is_skipped():
    rd = Minutes(GG_DAYS, TG.MON)
    c = gg_chart(rd, {**ALL_GG, "1m": GV.GG1.key})
    assert {f["tf"]: EO.KEY in f["tile"] for f in c["payload"]["frames"]} == {"15m": True, "5m": True, "1m": False}
    rd2 = Minutes(GG_DAYS, TG.MON)
    c = gg_chart(rd2, dict.fromkeys(ALL_GG, GV.GG1.key))           # only the 1-minute doc on file: nothing to read
    assert c["state"] == "ok" and rd2.calls == [] and EO.KEY not in set(keys_of(c))


# ── 4. Common Watch: Luk ─────────────────────────────────────────────────────────────────────────────────────────
LUK_DAYS = minutes(TG.MON, LUK_N)
LUK_FR = frames_of(LUK_DAYS, TG.MON, TL.NOW, luk=True)


def luk_chart(reader=None, short=False):
    tile = stored5(LUK_FR)
    if short:
        d = TL.read_doc("SHRT", [TL.setup_read(setup="parabolic_short")], tile=tile)
        rd, sym, setup = TL.readers(docs=[], short_docs=[d]), "SHRT", "parabolic_short"
    else:
        rd, sym, setup = TL.readers(docs=[TL.read_doc(tile=tile)]), "DDDD", "opening_range_high"
    if reader is not None:
        rd.minutes = reader
    return AL.chart(sym, setup, TL.NOW, rd)


@pytest.mark.parametrize("short", [False, True])
def test_luk_the_handed_reader_is_the_only_one_and_its_50_is_on_the_tile(short):
    rd = Minutes(LUK_DAYS, TG.MON)
    c = luk_chart(rd, short)
    assert c["state"] == "ok" and len(rd.calls) == 1
    assert rd.calls[0][1] == [str(d) for d in history_window(TG.MON, LUK_N)]
    (cv,) = c["payload"][EO.KEY]
    assert (cv["tone"], cv["label"]) == ("ema50", "5-min 50 EMA")
    close_to(cv["values"], want_50(LUK_FR.by["5m"]))
    assert [x["tone"] for x in c["payload"]["curves"]] == ["ema9", "ema21"]


# ── 5. both: no seam, a dead seam, a hole ────────────────────────────────────────────────────────────────────────
BOTH = pytest.mark.parametrize("chart,days", [(gg_chart, GG_DAYS), (luk_chart, LUK_DAYS)], ids=["gajjala", "luk"])


@BOTH
def test_NEGATIVE_no_minutes_on_the_reader_object_is_no_key_and_no_database(chart, days):
    c = chart()                                                    # `_get_mongo_coll` raises a BaseException here
    assert c["state"] == "ok" and EO.KEY not in set(keys_of(c))


@BOTH
def test_NEGATIVE_a_raising_reader_is_asked_once_and_the_chart_stays(chart, days):
    rd = Minutes(days, TG.MON, fail=True)
    c = chart(rd)
    assert c["state"] == "ok" and len(rd.calls) == 1 and plain(c) == plain(chart())


@BOTH
def test_NEGATIVE_the_newest_prior_session_missing_is_an_empty_key(chart, days):
    rd = Minutes(days, TG.MON)
    rd.days.pop(max(rd.days))
    p = chart(rd)["payload"]
    tiles = [f["tile"] for f in p["frames"]] if "frames" in p else [p]
    assert tiles and all(t[EO.KEY] == [] for t in tiles)            # tried, not provable: the page says so


def test_the_real_readers_carry_the_one_seam():
    assert AG.default_readers().minutes is EO.read_minutes and AL.default_readers().minutes is EO.read_minutes
    assert not hasattr(AS.default_readers(), "minutes")


# ── 6. Common Watch: Stock Fessor (today only) ───────────────────────────────────────────────────────────────────
def sf_chart(now, days=None):
    fr = frames_of(days or minutes(TG.MON, 0), TG.MON, now)
    doc = TS.day_doc(tile=GB.tile_payload(fr, "5m"))
    return AS.chart("AAAA", None, now, TS.readers([doc])), fr


def test_stockfessor_50_from_todays_50th_bar_with_no_read():
    c, fr = sf_chart(TS.NOW)                                       # 04:00 to 10:02 = 72 bars
    (cv,) = c["payload"][EO.KEY]
    assert (cv["tone"], cv["label"]) == ("ema50", "50 EMA")
    assert cv["values"][:49] == [None] * 49 and cv["values"][49] is not None
    close_to(cv["values"], want_50(fr.f5))
    assert [x["tone"] for x in c["payload"]["curves"]] == ["ema9", "ema21"]


def test_NEGATIVE_stockfessor_under_50_bars_or_a_frame_with_a_prior_session_is_an_empty_key():
    c, fr = sf_chart(datetime(2026, 12, 28, 8, 2, tzinfo=ET))
    assert 21 <= len(fr.f5) < 50 and c["state"] == "ok" and c["payload"][EO.KEY] == []
    c, _fr = sf_chart(TS.NOW, minutes(TG.MON, 1))                  # his stored 21 does not match: no guess
    assert c["state"] == "ok" and c["payload"][EO.KEY] == []


# ── 7. Common Watch: the daily charts ────────────────────────────────────────────────────────────────────────────
def daily(sym="ZZZ", df=None, **kw):
    return FR.daily_tile(sym, now=SAT, lines=[], frames_fn=lambda syms: {s: df for s in syms}, **kw)["tile"]


def test_daily_tiles_carry_all_three_over_the_whole_cached_frame():
    df = daily_bars(200)
    t = daily(df=df)
    assert t["curves"] == [] and [c["tone"] for c in t[EO.KEY]] == ["ema9", "ema21", "ema50"]
    for c, p in zip(t[EO.KEY], (9, 21, 50)):
        close_to(c["values"], full_ema(df["close"].tolist(), p)[-len(t["bars"]):])
    # the chip of this chart and the Antonacci column / `ema_read` serve one and the same number off the same closes
    pair = EL.last_pair(df["close"].tolist())
    assert {k: by_tone(t[EO.KEY])[k]["last"] for k in pair} == pair
    assert all(v is not None for v in by_tone(t[EO.KEY])["ema50"]["values"])     # warm: not the drawn window alone


def test_daily_bnf_keeps_its_own_average():
    t = daily(df=daily_bars(200), sma_n=BD.SMA_N)
    assert [c["tone"] for c in t["curves"]] == ["meanrev"] and len(t[EO.KEY]) == 3


def test_NEGATIVE_daily_a_short_frame_and_an_unfinished_day():
    t = daily(df=daily_bars(40))
    assert [c["tone"] for c in t[EO.KEY]] == ["ema9", "ema21"]
    assert daily(df=daily_bars(8))[EO.KEY] == []
    noon = datetime(2026, 12, 24, 12, 0, tzinfo=ET)                # today's unfinished bar is in neither
    spike = daily_bars(200)
    spike.iloc[-1, spike.columns.get_loc("close")] = 9999.0
    a, b = (FR.daily_tile("ZZZ", now=noon, lines=[], frames_fn=lambda s, d=d: {"ZZZ": d})["tile"]
            for d in (daily_bars(200), spike))
    assert a[EO.KEY] == b[EO.KEY]


# ── 8. nothing upstream: MCP and writes ──────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_the_mcp_list_and_bars_never_carry_or_build_it(monkeypatch, luk_day):
    from mcp_rs import tools as T
    from tests import _mcp_rs_fakes as F
    for name in ("attach", "attach_minutes", "from_closes", "read_minutes"):
        monkeypatch.setattr(EO, name, _refuse)
    docs = F.luk_docs()
    held = docs[LS.READS]
    for d in (held.values() if isinstance(held, dict) else held):
        d["tile"] = copy.deepcopy(stored5(luk_day[1]))
    with F.runtime(db=F.fake_db(docs)) as (fac, _acc):
        got = [T.call("list_setups", {"board": "luk", "sub": ""}),
               T.call("get_setup", {"board": "luk", "sub": LC.DEFAULT_SUB, "symbol": "AAA"})]
        cur = got[1]["data"]["page"]["next_cursor"]
        assert cur
        got.append(T.call("get_setup", {"board": "luk", "sub": LC.DEFAULT_SUB, "symbol": "AAA", "cursor": cur}))
    assert [e["status"] for e in got] == ["ok", "ok", "ok"] and fac.db.write_calls() == []
    assert EO.KEY not in set(keys_of(got)) and "50 EMA" not in json.dumps(got[2])


def test_NEGATIVE_the_real_reader_through_the_adapters_only_finds(monkeypatch):
    """The whole path down to the minute collection: one `find` a chart, and any other call on it refuses."""
    from tests.test_ema_overlay_2026_12_28 import Coll, docs_of
    for chart, days, sym in ((gg_chart, GG_DAYS, "AAAA"), (luk_chart, LUK_DAYS, "DDDD")):
        held = {k: v for k, v in days.items() if k != str(TG.MON)}
        coll = Coll(docs_of(held, sym))
        monkeypatch.setattr(DD, "_get_mongo_coll", lambda c=coll: c)
        assert EO.KEY in set(keys_of(chart(EO.read_minutes))) and len(coll.finds) == 1


def test_NEGATIVE_no_pass_board_or_mcp_module_names_the_overlay():
    """The key is made at serve time only. A pass, a builder or an MCP module that imports it would leak it upstream. The
    three that name it serve: the old Watch route, the runner chart's answer, Stock Fessor's `with_emas`."""
    from pathlib import Path
    root = Path(EO.__file__).resolve().parents[1]
    files = [p for d in ("mcp_rs", "chart_maps/gajjala", "chart_maps/gajjala_watch", "chart_maps/stockfessor", "push")
             for p in (root / d).rglob("*.py")]
    files += [p for p in (root / "chart_maps/luk").glob("*.py") if p.name != "card_frames.py"]
    assert len(files) > 50
    assert sorted(str(p.relative_to(root / "chart_maps")) for p in files
                  if "ema_overlay" in p.read_text(encoding="utf-8")) == [
        "gajjala_watch/api.py", "gajjala_watch/runchart.py", "stockfessor/board.py"]
