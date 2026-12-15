"""📊 The 🅰️ Past A+ volume-profile probe (spec aplusvp §4 `be-frames` step 4) — cache-only, read-only, honest when short.

Ajay 2026-12-15, verbatim: "Can I get volume profile in past A+ too please default on on all the charts".

Pins: the 11-29 helpers are IMPORTED (never copied); the provider guard counts and raises and is restored; the cache-only
loader never reaches the provider; every handle the card GET is given refuses writes; the probe's split uses THE card
GET's rule; an empty arm prints SHORT, records no number and exits 2; the fixture check rejects NaN / a missing key /
a wrong null; the probe's block IS `card_frames.build`'s for the same inputs. All in memory (the suite's Mongo guard).
"""
from __future__ import annotations

import json
from datetime import timedelta

import pytest

from chart_maps.gajjala import card_frames as CF
from chart_maps.gajjala import store as ST
from chart_maps.gajjala import variant as V
from chart_maps.gajjala_watch import vprofile as VP
from scripts import past_aplus_vprofile_probe_2026_12_15 as P
from scripts import watch_vprofile_probe_2026_11_29 as W
from tests.test_gajjala_card_frames_2026_11_16 import _g5_doc, _utc
from tests.test_gajjala_card_frames_on_demand_2026_11_18 import IN_RTH, S, SYM, Loader, SpyColl
from tests.test_gajjala_card_frames_vprofile_2026_12_15 import _wd

SRC = open(P.__file__, encoding="utf-8").read()
STOP, ODM = "STP", "ODM"


def _renamed(wd, sym):
    d = dict(wd)
    d["_id"] = d["symbol"] = sym
    return d


def _world(tiles=None):
    s5 = ST.GajjalaStore({ST.READS: W.ReadOnlyColl(SpyColl([_g5_doc(_utc(IN_RTH - timedelta(seconds=60)))]))})
    s1 = ST.GajjalaStore({ST.READS: W.ReadOnlyColl(SpyColl([]))}, variant=V.GG1, shared=s5)
    if tiles is None:
        tiles = [_wd(IN_RTH - timedelta(seconds=30)),
                 _renamed(_wd(IN_RTH - timedelta(seconds=V.stale_after_sec(V.GG1) + 60)), STOP)]
    return {"g5": s5, "g1": s1, "tiles": W.ReadOnlyColl(SpyColl(tiles))}


def _load(sym, day, force=False, **kw):
    return None if sym == P.NONE_SYMBOL else Loader()(sym, day, force)


def _get_day(sym, day):
    return sym != P.NONE_SYMBOL


# ── reuse, never copy ───────────────────────────────────────────────────────────────────────────────────────────────
def test_imports_the_11_29_helpers_never_copies():
    for name in ("ReadOnlyColl", "cache_load", "cached_day", "pairs_for", "_stats"):
        assert getattr(P, name) is getattr(W, name), name
    for banned in ("class ReadOnlyColl", "def cache_load", "def cached_day", "def pairs_for", "def _stats",
                   "volume_profile", "VP.compute(", "VP.tile_block(", "update_one", "insert_one", "--seed"):
        assert banned not in SRC, banned
    assert P.CountingLoad()._load is W.cache_load


# ── cache-only, read-only ───────────────────────────────────────────────────────────────────────────────────────────
def test_provider_guard_counts_raises_and_restores():
    from daytrading import data as dt_data
    real = dt_data._fetch_massive_minute
    g = P.ProviderGuard()
    try:
        with pytest.raises(RuntimeError, match="cache-only"):
            dt_data._fetch_massive_minute("AAA", S, S)
        assert g.calls == 1
    finally:
        g.restore()
    assert dt_data._fetch_massive_minute is real


@pytest.mark.parametrize("cached", [False, True])
def test_NEGATIVE_cache_only_loader_never_reaches_the_provider(monkeypatch, cached):
    from daytrading import data as dt_data
    frame = Loader()("X", S)
    monkeypatch.setattr(dt_data, "_mongo_get_day", lambda sym, day: frame if cached else None)
    g = P.ProviderGuard()
    try:
        ld = P.CountingLoad()
        got = ld("X", S, force=True)
        assert (got is None) is (not cached) and ld.calls == 1 and g.calls == 0
    finally:
        g.restore()


def test_NEGATIVE_every_write_verb_refused_and_the_real_world_is_wrapped(monkeypatch):
    rc = W.ReadOnlyColl(SpyColl([]))
    for verb in W.ReadOnlyColl.WRITES:
        with pytest.raises(RuntimeError, match="read-only"):
            getattr(rc, verb)({"_id": "X"})
    s5 = ST.GajjalaStore({ST.READS: SpyColl([])})
    monkeypatch.setattr(ST, "default", lambda: s5)
    monkeypatch.setattr(ST, "for_variant", lambda v=None: ST.GajjalaStore({ST.READS: SpyColl([])}, variant=V.GG1))
    monkeypatch.setattr(CF.WCOLLS, "colls", lambda db=None: {"tiles": SpyColl([])})
    w = P.real_world()
    assert isinstance(w["tiles"], W.ReadOnlyColl)
    assert isinstance(w["g5"].coll(ST.READS), W.ReadOnlyColl) and isinstance(w["g1"].coll(ST.READS), W.ReadOnlyColl)
    monkeypatch.setattr(CF.WCOLLS, "colls", lambda db=None: None)
    with pytest.raises(SystemExit):
        P.real_world()


def test_today_cards_reads_the_past_aplus_board(monkeypatch):
    from chart_maps.gajjala import tab as GT
    seen = []

    def fake(sub, **k):
        seen.append(sub)
        return {"tiles": [{"symbol": "AAA"}, {"x": 1}, "junk", {"symbol": "BBB"}]}
    monkeypatch.setattr(GT, "build", fake)
    from chart_maps.gajjala import constants as GC
    assert P.today_cards(IN_RTH) == ["AAA", "BBB"] and seen == [GC.PAST_APLUS_SUB]


# ── THE card GET's rule ─────────────────────────────────────────────────────────────────────────────────────────────
def test_split_uses_the_card_get_rule_and_agrees_with_its_answer():
    w = _world()
    kinds = P.classify(w["tiles"], [SYM, STOP, ODM], S, IN_RTH)
    assert kinds == {SYM: "fresh", STOP: "stopped", ODM: "on_demand"}
    for sym, kind in ((SYM, "fresh"), (STOP, "stopped")):
        st, c = P.watch_plan(w, [sym], IN_RTH)[0][2]()
        o = CF.build(sym, IN_RTH, stores=st)
        assert (o["vprofile"] is None) is (kind == "stopped") and c.calls == 0
    rows = P.session_tiles(w["tiles"], S, IN_RTH)
    assert [(r[0], r[1]) for r in rows] == [(SYM, False), (STOP, True)]


def test_card_get_restores_the_switch_even_on_a_fault(monkeypatch):
    w = _world()
    st = P.watch_plan(w, [SYM], IN_RTH)[0][2]()[0]
    assert "vprofile" not in P.card_get(SYM, IN_RTH, st, on=False) and CF.CARD_VPROFILE_ON is True
    assert P.card_get(SYM, IN_RTH, st, on=True)["vprofile"] is not None

    def boom(*a, **k):
        raise RuntimeError("down")
    monkeypatch.setattr(CF, "build", boom)
    with pytest.raises(RuntimeError):
        P.card_get(SYM, IN_RTH, st, on=False)
    assert CF.CARD_VPROFILE_ON is True


# ── --measure ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_measure_in_memory_both_arms_equal_loads_zero_watch_fetches_stopped_null():
    lines = []
    rc = P.measure(IN_RTH, world=_world(), cards=[SYM, STOP, ODM], get_day=_get_day, load=_load, repeats=1,
                   out=lines.append)
    txt = "\n".join(lines)
    assert rc == 0, txt
    assert "Watch-fresh 1 ['DPU']" in txt and "Watch-stopped 1 ['STP']" in txt and "on-demand 1 ['ODM']" in txt
    assert "stopped STP:" in txt and "vprofile null True · fetch calls 0" in txt
    assert "[watch] loader calls per GET OFF [0] · ON [0] · equal True" in txt
    assert "[on-demand] loader calls per GET OFF [2] · ON [2] · equal True" in txt
    assert "[watch] profiles non-null 1 · null 0" in txt and "[on-demand] profiles non-null 1 · null 0" in txt
    assert "NaN in body True" not in txt and "SHORT" not in txt


@pytest.mark.parametrize("cards", [[], [SYM], [ODM]])
def test_NEGATIVE_an_empty_arm_prints_short_records_no_number_and_exits_2(cards):
    lines = []
    rc = P.measure(IN_RTH, world=_world(), cards=cards, get_day=_get_day, load=_load, repeats=1, out=lines.append)
    assert rc == P.EXIT_SHORT == 2
    short = [ln for ln in lines if "SHORT" in ln]
    assert short and all("median" not in ln for ln in short)
    for label in ("[watch]", "[on-demand]"):
        arm = [ln for ln in lines if ln.startswith(label)]
        if any("SHORT" in ln for ln in arm):
            assert not any("median" in ln or "bytes" in ln for ln in arm)
    if not cards:
        assert not any("median" in ln for ln in lines)


def test_NEGATIVE_an_uncached_on_demand_card_is_short():
    lines = []
    plan = P.on_demand_plan(_world(), [ODM], S, IN_RTH, get_day=lambda s, d: False, load=_load, out=lines.append)
    assert plan == [] and any("SHORT" in ln and ODM in ln for ln in lines)


# ── --fixture ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _fx():
    return P.fixture(IN_RTH, world=_world(), cards=[SYM, STOP, ODM], get_day=_get_day, load=_load, out=lambda *_: None)


def test_fixture_in_memory_has_every_case_and_passes_its_check():
    fx = _fx()
    assert set(fx) == {"meta", *P.CASES} and fx["meta"]["omitted"] == [] and P.fixture_check(fx) == []
    assert fx["meta"]["cases"]["none"]["symbol"] == P.NONE_SYMBOL
    assert fx["watch"]["vprofile"]["stale"] is False and fx["on_demand"]["vprofile"] is not None
    assert fx["none"]["vprofile"] is None and fx["stopped"]["vprofile"] is None
    assert fx["stopped"]["frames"][2]["tile"]["bars"]
    assert all(list(fx[c])[-1] == "vprofile" for c in P.CASES)


def test_the_probes_block_is_card_frames_build_for_the_same_inputs():
    from rotation.api import _scrub
    fx = _fx()
    w = _world()
    ref = CF.build(SYM, IN_RTH, stores=(w["g5"], w["g1"], w["tiles"], P.CountingFetch()))
    assert fx["watch"]["vprofile"] == json.loads(json.dumps(_scrub(ref)))["vprofile"]
    assert fx["watch"]["vprofile"] == VP.served(w["tiles"].find_one({"_id": SYM}), as_of="15:29", stale=False)


@pytest.mark.parametrize("bad", ["nan", "missing_key", "none_not_null", "watch_null", "stopped_no_bars", "no_meta",
                                 "stale", "too_many_rows", "not_last"])
def test_NEGATIVE_fixture_check_rejects(bad):
    fx = _fx()
    if bad == "nan":
        fx["watch"]["vprofile"]["rows"][0][2] = float("nan")
    elif bad == "missing_key":
        fx["on_demand"]["vprofile"].pop("poc")
    elif bad == "none_not_null":
        fx["none"]["vprofile"] = fx["watch"]["vprofile"]
    elif bad == "watch_null":
        fx["watch"]["vprofile"] = None
    elif bad == "stopped_no_bars":
        fx["stopped"]["frames"][2]["tile"]["bars"] = []
    elif bad == "no_meta":
        fx.pop("meta")
    elif bad == "stale":
        fx["watch"]["vprofile"]["stale"] = True
    elif bad == "too_many_rows":
        from orderflow import tape as TP
        fx["watch"]["vprofile"]["rows"] = [[1.0, 1.1, 1, 1]] * (TP.PROFILE_BUCKETS + 1)
    elif bad == "not_last":
        fx["watch"]["levels"] = fx["watch"].pop("levels")
    assert P.fixture_check(fx) != []


def test_NEGATIVE_a_missing_case_is_omitted_and_said():
    said = []
    fx = P.fixture(IN_RTH, world=_world([_wd(IN_RTH - timedelta(seconds=30))]), cards=[SYM], get_day=_get_day,
                   load=_load, out=said.append)
    assert "stopped" not in fx and "on_demand" not in fx and set(fx["meta"]["omitted"]) == {"on_demand", "stopped"}
    assert any("omitted" in s for s in said) and P.fixture_check(fx) == []


def test_main_fixture_write_and_measure_short(tmp_path, capsys):
    out = tmp_path / "fx.json"
    rc = P.main(["--fixture", "--write", "--out", str(out)], now=IN_RTH, world=_world(), cards=[SYM, STOP, ODM],
                get_day=_get_day, load=_load)
    txt = capsys.readouterr().out
    assert rc == 0 and out.exists() and "provider calls 0" in txt
    body = json.loads(out.read_text(encoding="utf-8"))
    assert P.fixture_check(body) == [] and "NaN" not in out.read_text(encoding="utf-8")
    rc = P.main(["--measure"], now=IN_RTH, world=_world(), cards=[], get_day=_get_day, load=_load)
    assert rc == 2 and "provider calls 0" in capsys.readouterr().out


def test_NEGATIVE_main_refuses_to_write_a_bad_fixture(tmp_path, monkeypatch):
    out = tmp_path / "fx.json"
    monkeypatch.setattr(P, "fixture_check", lambda fx: ["forced"])
    rc = P.main(["--fixture", "--write", "--out", str(out)], now=IN_RTH, world=_world(), cards=[SYM],
                get_day=_get_day, load=_load)
    assert rc == P.EXIT_FIXTURE and not out.exists()
