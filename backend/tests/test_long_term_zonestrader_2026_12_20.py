"""📅 Long Term — Pankaj's CURRENT zones from his app ZonesTrader (2026-12-20, spec pankaj_zones §3.2, wp-foundation).

Ajay 2026-12-20, verbatim: "match pankaj's new zones please from his app" · "this is his website"
(https://zonestrader.com).

The ONE reader `long_term_list.zonestrader`: the pinned zones file, the Agg rule (three modes), the display order, the
chips / push scope, the label pin, and the frozen 11-12 study files. NEGATIVES: NVDA keeps none of its old ladder,
no new name carries an Agg, an unknown mode / scope fails closed, the two loaders cannot be crossed, every load fault is
ONE exception type.
"""
from __future__ import annotations

import ast
import copy
import hashlib
import json
from pathlib import Path

import pytest

from long_term_list import constants as C
from long_term_list import criteria as CR
from long_term_list import seed as SD
from long_term_list import zones as Z
from long_term_list import zonestrader as ZT

BACKEND = Path(__file__).resolve().parents[1]
FIX = Path(__file__).parent / "fixtures" / "long_term_list" / "zonestrader_capture_2026_12_20.json"
NEW_ON_SCREENED = ("AMD", "ASTS", "LNG", "SMCI", "SNDK")
GAP_ROWS = ("SNPS", "TJX", "AMZN", "LLY")


@pytest.fixture(scope="module")
def seed():
    return SD.load()


@pytest.fixture(scope="module")
def zt():
    return ZT.load()


@pytest.fixture(scope="module")
def cohort(seed):
    return SD.pankaj_entries(seed)


@pytest.fixture()
def pk(seed, zt):
    return ZT.zone_entries(zt, seed)


def _write(tmp_path, doc, name="zt.json") -> Path:
    p = tmp_path / name
    p.write_bytes(ZT.dumps(doc))
    return p


# ── the pinned file ──
def test_file_is_pinned_and_dated_by_the_constants(zt):
    raw = C.ZT_SEED_FILE.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == C.ZT_SEED_SHA256
    assert C.ZT_READ_ON.replace("-", "_") in C.ZT_SEED_FILE.name
    assert zt["read_on"] == C.ZT_READ_ON and zt["source_url"] == C.ZT_SOURCE_URL
    assert zt["schema"] == ZT.SCHEMA and zt["zone_keys"] == list(ZT.ZONE_KEYS)
    assert zt["capture_sha256"] == hashlib.sha256(FIX.read_bytes()).hexdigest()
    assert zt["capture_sha256"].startswith("8038a4ff")


def test_counts_136_rows_and_every_saved_name_is_listed(zt, cohort, pk):
    rows = ZT.rows(zt)
    assert len(rows) == 136
    assert sum(r["asset"] == "stock" for r in rows) == 134 and sum(r["asset"] == "etf" for r in rows) == 2
    with_zones = [r for r in rows if any(p is not None for p in r["zones"].values())]
    assert len(with_zones) == 105 and len(rows) - len(with_zones) == 31
    assert zt["counts"] == {"rows": 136, "stocks": 134, "etfs": 2, "with_zones": 105, "no_zones": 31}
    assert sum(e["cohort"] for e in pk.values()) == 40 and sum(not e["cohort"] for e in pk.values()) == 96
    assert set(cohort) <= set(pk)
    assert pk["BRK-B"]["sheet_symbol"] == "BRK.B" and pk["BRK-B"]["cohort"] is True
    assert ZT.rows(zt)[[r["sym"] for r in rows].index("BRK-B")]["sheet_symbol"] == "BRK.B"


# ── NVDA: his ladder moved ──
def test_nvda_carries_his_new_ladder_and_no_agg(pk, seed):
    z = pk["NVDA"]["zones"]
    assert z["C1"] == (145.0, 155.0) and z["C2"] == (110.0, 120.0) and z["C3"] == (80.0, 90.0)
    assert z["Agg"] == (None, None)


def test_NEGATIVE_nvda_keeps_nothing_of_the_old_ladder_and_the_frozen_seed_did_not_move(pk):
    for pair in pk["NVDA"]["zones"].values():
        assert pair not in ((190.0, 195.0), (165.0, 170.0), (205.0, 210.0))
    old = SD.pankaj_entries(SD.load())["NVDA"]["zones"]
    assert tuple(old["C1"]) == (190.0, 195.0) and tuple(old["Agg"]) == (205.0, 210.0)


def test_the_other_39_saved_names_keep_their_11_12_ladder(pk, cohort):
    others = [s for s in cohort if s != "NVDA"]
    assert len(others) == 39
    for s in others:
        for zk in ZT.ZONE_KEYS:
            assert pk[s]["zones"][zk] == tuple(cohort[s]["zones"][zk]), (s, zk)


def test_gld_slv_are_etfs_with_three_zones_and_no_agg(pk):
    assert pk["GLD"]["zones"] == {"Agg": (None, None), "C1": (320.0, 330.0), "C2": (290.0, 300.0),
                                  "C3": (250.0, 260.0)}
    assert pk["SLV"]["zones"] == {"Agg": (None, None), "C1": (35.0, 40.0), "C2": (25.0, 30.0), "C3": (15.0, 20.0)}
    for s in ("GLD", "SLV"):
        assert pk[s]["asset"] == "etf" and pk[s]["tier"] is None and pk[s]["zt"] is None
        assert pk[s]["cohort"] is False


def test_the_31_no_zone_names_read_no_zone_at_any_price(zt, pk):
    order = ZT.zone_order()
    at = {r["sym"]: r.get("at_capture") or {} for r in ZT.rows(zt)}
    none = [s for s, e in pk.items() if all(p == (None, None) for p in e["zones"].values())]
    assert len(none) == 31 and {"FSLR", "ODFL", "EOG", "CRWV", "HUT", "WULF"} <= set(none)
    for s in none:
        assert Z.pankaj_bands(pk[s], order) == []
        for price in (1.0, 50.0, 500.0, 5000.0, at[s].get("price")):
            r = CR.zone_read(pk[s]["zones"], price, "2026-12-18", order)
            assert r["n_zones"] == 0 and r["in"] == [], (s, price)


def test_NEGATIVE_no_at_capture_key_reaches_an_entry(zt, pk):
    keys = set()
    for r in ZT.rows(zt):
        keys |= set(r.get("at_capture") or {})
    assert keys == {"price", "status", "changed", "ytd_high"}
    for e in pk.values():
        assert "at_capture" not in e and not (keys & set(e)), e["sym"]


# ── Agg [C2] ──
def test_agg_default_keep_unchanged_carries_25(pk, cohort):
    assert C.PANKAJ_AGG_MODE == "keep_unchanged"
    carried = {s: e["zones"]["Agg"] for s, e in pk.items() if e["zones"]["Agg"] != (None, None)}
    assert len(carried) == 25
    for s, pair in carried.items():
        assert pair == tuple(cohort[s]["zones"]["Agg"]), s
    assert ZT.agg_dropped() == ["NVDA"]
    assert sum(tuple(e["zones"]["Agg"]) != (None, None) for e in cohort.values()) == 26


def test_NEGATIVE_no_new_name_carries_an_agg(pk):
    for s, e in pk.items():
        if not e["cohort"]:
            assert e["zones"]["Agg"] == (None, None), s


def test_a_changed_ladder_drops_that_names_agg(zt, seed):
    syn = copy.deepcopy(zt)
    row = next(r for r in syn["rows"] if r["sym"] == "TSM")
    row["zones"]["C2"] = [300.0, 315.0]
    pk = ZT.zone_entries(syn, seed)
    assert pk["TSM"]["zones"]["Agg"] == (None, None)
    assert ZT.agg_dropped(seed, syn) == ["TSM", "NVDA"]


def test_keep_cohort_carries_all_26_incl_nvda(monkeypatch, zt, seed):
    monkeypatch.setattr(C, "PANKAJ_AGG_MODE", "keep_cohort")
    pk = ZT.zone_entries(zt, seed)
    assert sum(e["zones"]["Agg"] != (None, None) for e in pk.values()) == 26
    assert pk["NVDA"]["zones"]["Agg"] == (205.0, 210.0)
    assert ZT.agg_dropped(seed, zt) == []
    assert ZT.zone_order(seed) == ("Agg", "C1", "C2", "C3")


def test_drop_removes_the_agg_key_everywhere(monkeypatch, zt, seed):
    monkeypatch.setattr(C, "PANKAJ_AGG_MODE", "drop")
    pk, order = ZT.current(seed, zt)
    assert all("Agg" not in e["zones"] for e in pk.values())
    assert order == ZT.zone_order(seed) == ("C1", "C2", "C3")
    assert len(ZT.agg_dropped(seed, zt)) == 26


@pytest.mark.parametrize("mode", ["", "keep", "KEEP_UNCHANGED", None, "all"])
def test_NEGATIVE_an_unknown_agg_mode_fails_closed(monkeypatch, zt, seed, mode):
    monkeypatch.setattr(C, "PANKAJ_AGG_MODE", mode)
    for call in (lambda: ZT.current(seed, zt), lambda: ZT.zone_entries(zt, seed), lambda: ZT.zone_order(seed)):
        with pytest.raises(ZT.ZtSeedChanged):
            call()


# ── order ──
def test_display_order(pk, cohort):
    syms = list(pk)
    scored = [s for s in syms if pk[s]["asset"] == "stock" and pk[s]["zt"] is not None]
    unscored = [s for s in syms if pk[s]["asset"] == "stock" and pk[s]["zt"] is None]
    assert len(unscored) == 15
    assert syms == scored + unscored + ["GLD", "SLV"]
    zts = [pk[s]["zt"] for s in scored]
    assert zts == sorted(zts, reverse=True)
    assert [s for s in syms if s in cohort] == list(cohort)          # the 40 keep their saved relative order
    assert syms[0] == "TSM"


def test_entry_keys(pk):
    for e in pk.values():
        assert {"sym", "sheet_symbol", "tier", "zt", "zones"} <= set(e)
        assert set(e) == {"sym", "sheet_symbol", "tier", "zt", "asset", "cohort", "zones"}


# ── chips / rows / push scope ──
def test_chips_and_row_names(seed, pk):
    ch = ZT.chips(seed, pk)
    old = SD.chips(seed)
    for s in SD.pankaj_entries(seed):
        assert ch[s] == old[s]
    for s in NEW_ON_SCREENED:
        assert ch[s][-1] == C.PANKAJ_KEY and ch[s][:-1] == old[s]
    new = [s for s in ch if s not in old]
    assert len(new) == 91 and all(ch[s] == [C.PANKAJ_KEY] for s in new) and len(ch) == 200
    assert len([s for s, v in ch.items() if v == [C.PANKAJ_KEY]]) == 126          # the 🧭 table: 35 saved + 91 new
    assert new == [s for s in pk if s not in old]                                   # appended in display order
    assert ZT.row_names(seed, pk) == list(ch)
    assert list(ch)[:len(old)] == list(old)


def test_NEGATIVE_row_names_fit_the_one_body_live_read(seed, pk):
    from chart_maps import live_card
    n = len(ZT.row_names(seed, pk))
    assert n <= live_card.cap(), (f"{n} rows > the one-body live read cap {live_card.cap()} — the Today column "
                                  f"would go blank for every row")


def test_push_symbols_cohort_is_the_40(seed, pk):
    assert C.ZONE_PUSH_SCOPE == "cohort"
    ps = ZT.push_symbols(seed, pk)
    assert isinstance(ps, frozenset) and ps == frozenset(SD.pankaj_entries(seed)) and len(ps) == 40
    for s in ("MU", "GLD", "ENPH", "UNH", "ASTS"):
        assert s not in ps


def test_push_symbols_all(monkeypatch, seed, pk):
    monkeypatch.setattr(C, "ZONE_PUSH_SCOPE", "all")
    assert ZT.push_symbols(seed, pk) == frozenset(pk) and len(pk) == 136


@pytest.mark.parametrize("scope", ["", "everyone", None, "COHORT"])
def test_NEGATIVE_an_unknown_scope_fails_closed(monkeypatch, seed, zt, pk, scope):
    monkeypatch.setattr(C, "ZONE_PUSH_SCOPE", scope)
    with pytest.raises(ZT.ZtSeedChanged):
        ZT.push_symbols(seed, pk)
    with pytest.raises(ZT.ZtSeedChanged):
        ZT.current(seed, zt)


def test_zones_id_moves_with_the_sha_and_the_mode(monkeypatch):
    a = ZT.zones_id()
    assert a == f"{C.ZT_SEED_FILE.name}:{C.ZT_SEED_SHA256[:12]}:{C.PANKAJ_AGG_MODE}"
    monkeypatch.setattr(C, "ZT_SEED_SHA256", "f" * 64)
    b = ZT.zones_id()
    monkeypatch.setattr(C, "PANKAJ_AGG_MODE", "drop")
    c = ZT.zones_id()
    assert len({a, b, c}) == 3


# ── the label [C4] ──
def test_label_constant_equals_the_files_label(zt):
    assert C.ZT_LABEL is None and zt.get("label") is None and C.ZT_LABEL == zt.get("label")


@pytest.mark.parametrize("bad", ["", "   ", 5, None, ["x"]])
def test_NEGATIVE_a_bad_capture_label_is_an_error(bad):
    doc = json.loads(FIX.read_text(encoding="utf-8"))
    doc["label"] = bad
    v = ZT.validate_capture(doc)
    assert any("label" in e for e in v["errors"])
    with pytest.raises(ZT.ZtSeedChanged):
        ZT.build_seed(doc, read_on="2026-12-20")


# ── the frozen study [never moved] ──
def test_frozen_study_pins():
    assert hashlib.sha256(C.SEED_FILE.read_bytes()).hexdigest() == C.SEED_SHA256
    assert C.SEED_SHA256.startswith("74ecc4e3")
    assert hashlib.sha256(C.BASELINE_FILE.read_bytes()).hexdigest() == \
        "c34e899ff0159657e1f117d3359192fe5ea074dc2ce62cc8fbfca4b15b9d2a68"
    assert C.SAVED_ON == "2026-11-12" and C.SEED_FILE.name == "seed_2026_11_12.json"
    s = SD.load()
    assert len(SD.unique_names(s)) == 109 and len(SD.screened_names(s)) == 74 and len(SD.pankaj_entries(s)) == 40


def test_NEGATIVE_the_two_loaders_cannot_be_crossed():
    with pytest.raises(ZT.ZtSeedChanged):
        ZT.load(C.SEED_FILE, sha=None)
    with pytest.raises(SD.SeedChanged):
        SD.load(C.ZT_SEED_FILE, sha=None)
    with pytest.raises(ZT.ZtSeedChanged):
        ZT.load(C.SEED_FILE)                                          # the default sha is the ZonesTrader pin


def test_zt_seed_changed_is_caught_by_every_existing_seed_handler():
    assert issubclass(ZT.ZtSeedChanged, SD.SeedChanged)


# ── load: strict, ONE exception type ──
def _raises_zt(path, **kw):
    with pytest.raises(Exception) as ei:
        ZT.load(path, **kw)
    assert type(ei.value) is ZT.ZtSeedChanged, type(ei.value)
    return str(ei.value)


def test_NEGATIVE_sha_mismatch(tmp_path, zt):
    doc = copy.deepcopy(zt)
    doc["notes"] = doc["notes"] + ["x"]
    p = _write(tmp_path, doc)
    assert "sha256" in _raises_zt(p)
    ZT.load(p, sha=None)                                              # the same bytes parse when the sha is skipped


def test_NEGATIVE_missing_file(tmp_path):
    _raises_zt(tmp_path / "nope.json")
    _raises_zt(tmp_path / "nope.json", sha=None)


def test_NEGATIVE_nan_literal(tmp_path):
    txt = C.ZT_SEED_FILE.read_text(encoding="utf-8").replace('"zt": 0.8', '"zt": NaN', 1)
    assert "NaN" in txt
    p = tmp_path / "nan.json"
    p.write_text(txt, encoding="utf-8")
    _raises_zt(p, sha=None)
    p.write_text(txt.replace("NaN", "Infinity"), encoding="utf-8")
    _raises_zt(p, sha=None)


def test_NEGATIVE_bad_json(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text("{not json", encoding="utf-8")
    _raises_zt(p, sha=None)


@pytest.mark.parametrize("pair", [[155.0, 145.0], [150.0, 150.0], [0.0, 10.0], [True, 5.0], [145.0], "145-155"])
def test_NEGATIVE_a_bad_zone_pair(tmp_path, zt, pair):
    doc = copy.deepcopy(zt)
    next(r for r in doc["rows"] if r["sym"] == "NVDA")["zones"]["C1"] = pair
    _raises_zt(_write(tmp_path, doc), sha=None)


def test_NEGATIVE_duplicate_sym(tmp_path, zt):
    doc = copy.deepcopy(zt)
    doc["rows"].append(copy.deepcopy(doc["rows"][0]))
    assert "duplicate" in _raises_zt(_write(tmp_path, doc), sha=None)


@pytest.mark.parametrize("zk", ["Agg", "C4"])
def test_NEGATIVE_a_zone_key_outside_zonestrader(tmp_path, zt, zk):
    doc = copy.deepcopy(zt)
    next(r for r in doc["rows"] if r["sym"] == "TSM")["zones"][zk] = [400.0, 410.0]
    _raises_zt(_write(tmp_path, doc), sha=None)


@pytest.mark.parametrize("schema", [2, 0, None, "1", True])
def test_NEGATIVE_schema(tmp_path, zt, schema):
    doc = copy.deepcopy(zt)
    doc["schema"] = schema
    _raises_zt(_write(tmp_path, doc), sha=None)


@pytest.mark.parametrize("label", ["", 5, ["a"]])
def test_NEGATIVE_file_label(tmp_path, zt, label):
    doc = copy.deepcopy(zt)
    doc["label"] = label
    _raises_zt(_write(tmp_path, doc), sha=None)


@pytest.mark.parametrize("field,value", [("asset", "fund"), ("tier", "ABCD"), ("zt", "8.3"), ("zt", True),
                                         ("sym", "brk.b"), ("sym", "")])
def test_NEGATIVE_a_bad_row_field(tmp_path, zt, field, value):
    doc = copy.deepcopy(zt)
    doc["rows"][0][field] = value
    _raises_zt(_write(tmp_path, doc), sha=None)


def test_NEGATIVE_no_rows(tmp_path, zt):
    doc = copy.deepcopy(zt)
    doc["rows"] = []
    _raises_zt(_write(tmp_path, doc), sha=None)


# ── an accepted out-of-order file LOADS [C8] ──
def _capture():
    return json.loads(FIX.read_text(encoding="utf-8"))


def _swapped_capture():
    cap = _capture()
    row = next(r for r in cap["rows"] if r["symbol"] == "NVDA")
    row["c1"], row["c2"] = row["c2"], row["c1"]
    return cap


def test_an_accepted_out_of_order_file_loads_as_published(tmp_path):
    doc = ZT.build_seed(_swapped_capture(), read_on="2026-12-20", accept_out_of_order=True)
    p = _write(tmp_path, doc)
    got = ZT.load(p, sha=None)
    assert [o["sym"] for o in got["order_reports"]] == ["NVDA"]
    nv = next(r for r in got["rows"] if r["sym"] == "NVDA")
    assert nv["zones"]["C1"] == [110.0, 120.0] and nv["zones"]["C2"] == [145.0, 155.0]


def test_NEGATIVE_an_unaccepted_or_invented_order_report_raises(tmp_path, zt):
    with pytest.raises(ZT.ZtSeedChanged):
        ZT.build_seed(_swapped_capture(), read_on="2026-12-20")
    doc = ZT.build_seed(_swapped_capture(), read_on="2026-12-20", accept_out_of_order=True)
    doc["order_reports"] = []
    assert "order_reports" in _raises_zt(_write(tmp_path, doc, "a.json"), sha=None)
    healthy = copy.deepcopy(zt)
    healthy["order_reports"] = [{"sym": "TSM", "upper": "C1", "lower": "C2", "text": "TSM: invented"}]
    assert "order_reports" in _raises_zt(_write(tmp_path, healthy, "b.json"), sha=None)


def test_order_reports_flags_overlap_and_step_up_only():
    rows = [{"sym": "A", "zones": {"C1": [100.0, 110.0], "C2": [90.0, 100.0], "C3": None}},       # touching: ok
            {"sym": "B", "zones": {"C1": [100.0, 110.0], "C2": [95.0, 101.0], "C3": None}},       # overlap
            {"sym": "C", "zones": {"C1": None, "C2": [50.0, 60.0], "C3": [55.0, 70.0]}},          # step up
            {"sym": "D", "zones": {"C1": [100.0, 110.0], "C2": None, "C3": [120.0, 130.0]}}]      # skips C2
    got = ZT.order_reports(rows)
    assert [(o["sym"], o["upper"], o["lower"]) for o in got] == [("B", "C1", "C2"), ("C", "C2", "C3"),
                                                                 ("D", "C1", "C3")]
    assert ZT.order_reports(ZT.rows(ZT.load())) == []


def test_gap_rows_are_carried_as_published(pk):
    assert pk["SNPS"]["zones"]["C1"] == (None, None) and pk["SNPS"]["zones"]["C2"] == (260.0, 285.0)
    assert pk["LLY"]["zones"]["C1"] == (None, None) and pk["LLY"]["zones"]["C3"] == (625.0, 700.0)
    notes = ZT.load()["notes"]
    for s in GAP_ROWS:
        assert any(n.startswith(f"{s}: ") for n in notes), s


def test_house_symbol():
    assert ZT.house_symbol(" brk.b ") == "BRK-B" and ZT.house_symbol("NVDA") == "NVDA"
    for bad in ("", "  ", "A.B.C.D.E.F.G", "1ABC", "AB CD", None, 5):
        with pytest.raises(ValueError):
            ZT.house_symbol(bad)


# ── source [P4] ──
def test_NEGATIVE_no_top_level_function_named_entries():
    tree = ast.parse((BACKEND / "long_term_list" / "zonestrader.py").read_text(encoding="utf-8"))
    names = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    assert "entries" not in names and "zone_entries" in names


def test_NEGATIVE_reader_never_imports_words():
    tree = ast.parse((BACKEND / "long_term_list" / "zonestrader.py").read_text(encoding="utf-8"))
    mods = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom):
            mods |= {a.name for a in n.names} | {n.module or ""}
        elif isinstance(n, ast.Import):
            mods |= {a.name for a in n.names}
    assert "words" not in mods
