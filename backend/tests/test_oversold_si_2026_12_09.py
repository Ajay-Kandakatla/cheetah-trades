"""🩳 Short interest on 🪫 Oversold (spec ossi rev 2, 2026-12-09) — chart_maps/oversold_si, B1-B9.

Ajay 2026-12-09: "Now sort by most over sold with high short interest." → "yes" (an SI column + an "oversold + high SI"
view). Blocks go through the REAL `short_interest.read.si_block` unless the test says FROZEN (the live 16-name capture,
tests/fixtures/oversold_si_blocks_2026_12_09.json). No Mongo, no network: the reader is injected or the db is fake.
"""
import ast
import copy
import json
import math
import re
from datetime import date
from pathlib import Path

import pytest

from chart_maps import high_beta_tab as HB
from chart_maps import oversold_si as OSI
from chart_maps import oversold_tab as OT
from short_interest import client as SIC
from short_interest import read as SR

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
SRC_PATH = BACKEND / "chart_maps" / "oversold_si.py"
BLOCKS = json.loads((BACKEND / "tests" / "fixtures" / "oversold_si_blocks_2026_12_09.json").read_text(encoding="utf-8"))
TODAY = date(2026, 12, 9)
DUE = date(2026, 12, 11)                  # next_due_on of the 2026-11-13 settlement (SR.freshness)
AFTER = date(2026, 12, 12)
SETTLE = "2026-11-13"
BANNED = "b" + "ounce"


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _doc(sym="X", si=5_000_000, fl=20_000_000, so=30_000_000, sd=SETTLE):
    return {"_id": sym, "v": 2, "symbol": sym, "short_interest": si, "settlement_date": sd, "float_shares": fl,
            "shares_outstanding": so, "avg_daily_volume": 1_000_000, "days_to_cover": 5.0}


def _blk(today=TODAY, basis=None, **kw):
    """The REAL house block for a synthetic doc."""
    return SR.si_block(_doc(**kw), today, basis=basis)


def _frozen(sym, **over):
    b = copy.deepcopy(BLOCKS["blocks"][sym])
    b.update(over)
    return b


def _row(sym, rsi=20.0, si=None, tags=("wilder",), state="ok", cohorts=("scan",), pinned=False):
    return {"symbol": sym, "rsi14": rsi, "tags": list(tags), "state": state, "cohorts": list(cohorts),
            "pinned": pinned, "si": si}


def _attach_view(rows, blocks, today=TODAY):
    meta = OSI.attach(rows, blocks, today=today)
    return meta, OSI.view_block(rows, meta)


def _served_strings(view, lines):
    out = [view["label"], view["column"], view["count_line"], view["due_line"]]
    if view.get("fault"):
        out.append(view["fault"])
    return out + list(lines)


def _live_rows():
    return [{"symbol": s, **r, "cohorts": ["scan"], "pinned": s in OT.PINNED} for s, r in BLOCKS["rows"].items()]


# ---------------------------------------------------------------------------
# B1 source pins
# ---------------------------------------------------------------------------
def test_B1_source_pins(monkeypatch):
    src = SRC_PATH.read_text(encoding="utf-8")
    assert OSI.cut() == float(SIC.SI_HIGH_PCT)
    monkeypatch.setattr(SIC, "SI_HIGH_PCT", 33.5)
    assert OSI.cut() == 33.5                                                   # read at CALL time
    assert not re.search(r"(?<![\d.\-])20(?![\d.\-])", src)
    assert re.search(r"(?<![\d.\-])20(?![\d.\-])", "x = 20\n") and not re.search(r"(?<![\d.\-])20(?![\d.\-])", "2026")
    for w in ("key_levels", "load_latest_shared", "entry_check", "si_track", "source_audit", "source_check"):
        assert w not in src, w
    tree = ast.parse(src)
    top, lazy = set(), set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            top |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            top |= {f"{node.module}.{a.name}" for a in node.names}
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            for sub in ast.walk(node):
                if isinstance(sub, ast.ImportFrom):
                    lazy |= {f"{sub.module}.{a.name}" for a in sub.names}
                elif isinstance(sub, ast.Import):
                    lazy |= {a.name for a in sub.names}
    assert top <= {"logging", "math", "numbers", "typing.Optional", "short_interest.client", "short_interest.read"}
    assert lazy == {"chart_maps.gajjala.high_si"}
    assert not any(isinstance(n, (ast.Div, ast.FloorDiv)) for n in ast.walk(tree))
    from tests.test_oversold_tab_2026_12_09 import _violations
    assert _violations(src) == []
    calls = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
            parts, f = [], n.func
            while isinstance(f, ast.Attribute):
                parts.append(f.attr)
                f = f.value
            if isinstance(f, ast.Name):
                calls.add(".".join([f.id] + parts[::-1]))
    assert {c for c in calls if c.split(".")[0] in ("SR", "SIC")} == {"SR.SCK.flagged"}
    assert {c for c in calls if c.split(".")[0] == "high_si"} == {"high_si.si_blocks"}
    assert OSI.ROW_OK == OT.STATES[0]
    assert set(OSI.STATES) <= set(OSI.BUCKETS) | {"ok"} and set(OSI.ROW_KEYS) == set(OSI.cell(_blk(), 0.0))


# ---------------------------------------------------------------------------
# B2 the cell
# ---------------------------------------------------------------------------
def test_B2_cell_confirmed_above_the_cut():
    b = _blk(basis={})
    c = OSI.cell(b, OSI.cut())
    assert c["state"] == "ok" and c["high"] and c["pct"] == b["pct_of_float"]
    assert not c["unconfirmed"] and not c["contested"] and c["checked"]
    assert c["mark"] is None and c["note"] is None and c["chip"] == b["chip"] and c["title"] == b["title"]
    assert (c["tier"], c["float_check"], c["settlement_date"], c["headline_basis"]) == \
           (b["tier"], b["float_check"], b["settlement_date"], "float")


def test_B2_cell_unconfirmed_akan_shape():
    b = _blk(basis={}, so=200_000_000)
    assert b["float_check"] == SR.FLOAT_UNCONFIRMED and SR.FLOAT_UNCONFIRMED_WORD in b["chip"]
    c = OSI.cell(b, OSI.cut())
    assert c["unconfirmed"] and c["mark"] == OSI.MARK_FLOAT and c["note"] is None
    assert (c["chip"] + (c["note"] or "")).count(SR.FLOAT_UNCONFIRMED_WORD) == 1


def test_B2_cell_no_shares_outstanding_float_check_not_possible():
    b = _blk(basis={}, so=None)
    assert b["float_check"] == SR.FLOAT_UNCHECKED
    c = OSI.cell(b, OSI.cut())
    assert c["unconfirmed"] and c["mark"] == OSI.MARK_FLOAT and OSI.WORD_NO_CONFIRM in c["note"]


def test_B2_cell_contested_is_the_house_predicate(monkeypatch):
    sbet = _frozen("SBET")
    c = OSI.cell(sbet, OSI.cut())
    assert c["contested"] and c["mark"] == OSI.MARK_FLOAT and SR.SCK.SHORT_SOURCES in c["chip"]
    assert SR.SCK.SHORT_SOURCES not in (c["note"] or "")
    monkeypatch.setattr(SR.SCK, "flagged", lambda blk: False)
    off = OSI.cell(sbet, OSI.cut())
    assert not off["contested"] and off["mark"] is None
    monkeypatch.setattr(SR.SCK, "flagged", lambda blk: True)
    on = OSI.cell(_frozen("ABR"), OSI.cut())
    assert on["contested"] and on["mark"] == OSI.MARK_FLOAT and SR.SCK.SHORT_SOURCES in on["note"]


def test_B2_cell_not_checked_and_under_the_cut():
    c = OSI.cell(_blk(), OSI.cut())
    assert c["checked"] is False and c["high"] and c["note"] == OSI.WORD_NOT_CHECKED and c["mark"] is None
    under = _blk(si=3_000_000, so=None)                               # 15% of float, no basis, no shares out
    u = OSI.cell(under, OSI.cut())
    assert u["state"] == "ok" and not u["high"] and u["note"] is None and u["mark"] is None
    assert not u["unconfirmed"] and not u["contested"] and u["checked"] is False


def test_B2_cell_stale_and_stale_suspect():
    st = _blk(today=AFTER)
    c = OSI.cell(st, OSI.cut())
    assert st["status"] == "stale" and c["state"] == "stale" and c["pct"] is None and not c["high"]
    assert OSI.WORD_STALE in c["chip"] and c["note"] is None
    sus = _blk(today=AFTER, fl=40_000_000, so=20_000_000)
    assert sus["float_suspect"] and OSI.cell(sus, OSI.cut())["state"] == "stale"


@pytest.mark.parametrize("case", ["suspect", "no_float_on_file", "refused"])
def test_B2_NEGATIVE_no_usable_float_is_never_compared(case):
    if case == "suspect":
        b = _blk(fl=40_000_000, so=20_000_000)
        assert b["float_suspect"]
    elif case == "no_float_on_file":
        b = _blk(fl=None, so=20_000_000)
    else:
        b = _frozen("SNEX", pct_of_shares_out=OSI.cut() + 5)
        assert b["basis"]["float_refused"]
    assert b["headline_basis"] == "shares_out" and b["pct_of_shares_out"] >= OSI.cut()
    c = OSI.cell(b, OSI.cut())
    assert c["state"] == "no_float" and c["pct"] is None and c["high"] is False and c["note"] == OSI.WORD_NO_FLOAT
    assert OSI.bucket(_row("N", si=c)) == "no_float"
    _, v = _attach_view([_row("N")], {"N": b})
    assert v["order"] == [] and v["counts"]["no_float"] == 1 and v["counts"]["kept"] == 0


@pytest.mark.parametrize("bad", [None, {}, "no_record", "chip_none", "chip_empty", [1], "a string", 7])
def test_B2_NEGATIVE_junk_reads_blank_never_zero(bad):
    if bad == "no_record":
        bad = SR.si_block({"_id": "Z", "symbol": "Z"}, TODAY)
        assert bad["status"] == "no_record"
    elif bad == "chip_none":
        bad = dict(_blk(), chip=None)
    elif bad == "chip_empty":
        bad = dict(_blk(), chip="")
    assert OSI.cell(bad, OSI.cut()) is None


@pytest.mark.parametrize("pct", [float("nan"), float("inf"), True, "25"])
def test_B2_NEGATIVE_bad_pct_reads_no_pct(pct):
    c = OSI.cell(dict(_blk(), pct_of_float=pct), OSI.cut())
    assert c["state"] == "no_pct" and c["pct"] is None and not c["high"] and c["note"] == OSI.WORD_NO_PCT
    json.dumps(c, allow_nan=False)


def test_B2_NEGATIVE_a_chip_that_drops_a_required_word_gets_it_in_the_note():
    unc = _blk(basis={}, so=200_000_000)
    c = OSI.cell(dict(unc, chip=unc["chip"].replace(" · " + SR.FLOAT_UNCONFIRMED_WORD, "")), OSI.cut())
    assert c["note"] == SR.FLOAT_UNCONFIRMED_WORD
    st = _blk(today=AFTER)
    assert OSI.cell(dict(st, chip=st["chip"].replace(" · stale", "")), OSI.cut())["note"] == OSI.WORD_STALE
    sb = _frozen("SBET")
    c = OSI.cell(dict(sb, chip=sb["chip"].replace(" · " + SR.SCK.SHORT_SOURCES, "")), OSI.cut())
    assert c["note"] == SR.SCK.SHORT_SOURCES
    nf = _blk(fl=None)
    assert OSI.cell(dict(nf, chip=nf["chip"] + " · " + OSI.WORD_NO_FLOAT), OSI.cut())["note"] is None


# ---------------------------------------------------------------------------
# B3 the cut by name
# ---------------------------------------------------------------------------
def _cut_rows():
    blocks = {"HI": _blk(si=5_000_000, basis={}), "MID": _blk(si=4_400_000, basis={}),   # 25% / 22%
              "LOW": _blk(si=3_600_000, basis={})}                                         # 18%
    return [_row("HI", 10.0), _row("MID", 11.0), _row("LOW", 12.0)], blocks


def test_B3_the_cut_moves_membership_and_every_word(monkeypatch):
    rows, blocks = _cut_rows()
    _, base = _attach_view(rows, blocks)
    assert base["order"] == ["HI", "MID"]
    monkeypatch.setattr(SIC, "SI_HIGH_PCT", 23.0)
    rows, blocks = _cut_rows()
    _, up = _attach_view(rows, blocks)
    assert up["order"] == ["HI"] and up["cut_pct"] == 23.0
    assert up["label"].endswith("≥ 23% float") and "at or above 23% of float short" in up["count_line"]
    assert "23% of the float" in OSI.fold_lines(up, rsi_period=14)[2]
    monkeypatch.setattr(SIC, "SI_HIGH_PCT", 17.0)
    rows, blocks = _cut_rows()
    _, down = _attach_view(rows, blocks)
    assert down["order"] == ["HI", "MID", "LOW"]


def test_B3_boundary_is_at_or_above():
    c = OSI.cut()
    assert OSI.cell(_frozen("ABR", pct_of_float=c), c)["high"] is True
    assert OSI.cell(_frozen("ABR", pct_of_float=round(c - 0.01, 2)), c)["high"] is False


def test_B3_NEGATIVE_the_constant_changed_after_attach_moves_nothing(monkeypatch):
    rows, blocks = _cut_rows()
    meta = OSI.attach(rows, blocks, today=TODAY)
    before = OSI.view_block(rows, meta)
    lines_before = OSI.fold_lines(before, rsi_period=14)
    monkeypatch.setattr(SIC, "SI_HIGH_PCT", 50.0)
    after = OSI.view_block(rows, meta)
    assert after == before and OSI.fold_lines(after, rsi_period=14) == lines_before
    frozen = f"{meta['cut_pct']:g}%"
    for s in _served_strings(after, lines_before):
        for n in re.findall(r"(\d+(?:\.\d+)?)%", s):
            assert f"{float(n):g}%" == frozen, s
    assert "50%" not in json.dumps(after, ensure_ascii=False)


def test_B3_equality_with_the_house_float_check():
    blocks = [b for b in BLOCKS["blocks"].values()] + [_blk(), _blk(so=None), _blk(so=200_000_000),
                                                       _blk(si=3_000_000), _blk(si=4_000_000)]
    n = 0
    for b in blocks:
        if b.get("headline_basis") == "float" and b.get("status") == "ok":
            assert OSI.cell(b, OSI.cut())["high"] == (b["float_check"] is not None), b["chip"]
            n += 1
    assert n >= 10


# ---------------------------------------------------------------------------
# B4 order
# ---------------------------------------------------------------------------
def test_B4_order_rsi_then_higher_pct_then_a_to_z_none_last():
    c = OSI.cut()
    def k(sym, rsi, pct, **kw):
        return _row(sym, rsi, si=OSI.cell(_frozen("ABR", pct_of_float=pct), c), **kw)
    rows = [k("ZZZ", 25.0, 30.0), k("AAA", 25.0, 30.0), k("HIGHER", 25.0, 40.0), k("LOWEST", 5.0, c),
            k("NORSI", None, 90.0), k("LIST", 28.0, 50.0, cohorts=("long_term", "explosive", "added"), pinned=False)]
    meta = {"state": "ready", "today": TODAY.isoformat(), "cut_pct": c, "hits": frozenset(r["symbol"] for r in rows),
            "dues": {}}
    v = OSI.view_block(rows, meta)
    assert v["order"] == ["LOWEST", "HIGHER", "AAA", "ZZZ", "LIST", "NORSI"]
    # NEGATIVE: his-list rows are NOT lifted
    assert v["order"].index("LIST") > v["order"].index("ZZZ")


# ---------------------------------------------------------------------------
# B5 view_block
# ---------------------------------------------------------------------------
def _mixed():
    rows = [_row("K1", 12.0), _row("K2", 15.0), _row("U", 11.0), _row("P", 71.0, tags=(), pinned=True,
                                                                         cohorts=("added",)),
            _row("N", None, state="stale"), _row("R", 13.0), _row("S", 14.0), _row("F", 16.0), _row("X", 17.0)]
    blocks = {"K1": _blk(), "K2": _frozen("IMVT"), "U": _blk(si=3_000_000, basis={}), "P": _blk(basis={}),
              "N": _blk(basis={}), "R": SR.si_block({"_id": "R", "symbol": "R"}, TODAY), "S": _frozen("ABR",
              status="stale", stale=True), "F": _blk(fl=None), "X": dict(_blk(), pct_of_float=float("nan"))}
    return rows, blocks


def test_B5_partition_counts_and_the_mixed_count_line():
    rows, blocks = _mixed()
    _, v = _attach_view(rows, blocks)
    c = v["counts"]
    assert v["state"] == "ready" and v["fault"] is None
    assert sum(c[b] for b in OSI.BUCKETS) == c["listed"] == len(rows)
    assert len(v["order"]) == c["kept"] == 2 and v["order"] == ["K1", "K2"]
    for k in ("kept_unconfirmed", "kept_contested", "kept_unchecked"):
        assert c[k] <= c["kept"]
    assert c["kept_unconfirmed"] == 1 and c["kept_contested"] == 1                  # IMVT counts in both
    assert v["count_line"] == ("2 of 9 listed names at or above 20% of float short · ⚠ 1 float unconfirmed · "
                               "⚠ 1 float sources disagree · 1 share count not checked · left out: 1 under 20% · "
                               "2 not tagged oversold · 1 no record · 1 stale · 1 no usable float · 1 no % on file · "
                               "FINRA settlement 2026-11-13")
    lines = OSI.fold_lines(v, rsi_period=14)
    for s in _served_strings(v, lines):
        assert not re.search(r"\bconfirmed\b", s, re.IGNORECASE), s


def test_B5_count_line_drops_zero_segments_and_all_stale():
    _, v = _attach_view([_row("K", 10.0), _row("U", 11.0)], {"K": _blk(basis={}), "U": _blk(si=3_000_000)})
    assert v["count_line"] == ("1 of 2 listed names at or above 20% of float short · left out: 1 under 20% · "
                               "FINRA settlement 2026-11-13")
    _, s = _attach_view([_row("A", 10.0), _row("B", 11.0)], {"A": _blk(today=AFTER), "B": _blk(today=AFTER)},
                        today=AFTER)
    assert s["count_line"] == ("0 of 2 listed names at or above 20% of float short · left out: 0 under 20% · "
                               "2 stale · FINRA settlement 2026-11-13")
    assert s["order"] == [] and s["state"] == "ready"


def test_B5_NEGATIVE_the_row_gate_pinned_and_unread_rows_are_never_kept():
    rows, blocks = _mixed()
    _, v = _attach_view(rows, blocks)
    p = [r for r in rows if r["symbol"] == "P"][0]
    n = [r for r in rows if r["symbol"] == "N"][0]
    assert p["si"]["high"] and n["si"]["high"]                         # both above the cut on their own
    assert OSI.bucket(p) == OSI.bucket(n) == "not_oversold"
    assert "P" not in v["order"] and "N" not in v["order"]
    assert v["counts"]["not_oversold"] == 2 and "2 not tagged oversold" in v["count_line"]
    assert not OSI.oversold(p) and not OSI.oversold(n) and not OSI.oversold(None)


@pytest.mark.parametrize("meta", [None, "unread", {"state": "unread", "cut_pct": 20.0}, {"state": "weird"}])
def test_B5_NEGATIVE_unread_meta(meta):
    rows, _ = _mixed()
    if meta == "unread":
        meta = OSI.attach(rows, None, today=TODAY)
    v = OSI.view_block(rows, meta)
    assert v["state"] == "unread" and v["order"] == [] and isinstance(v["fault"], str)
    assert v["label"] in v["fault"] and "no record" in v["fault"]
    assert all(v["counts"][b] == 0 for b in OSI.BUCKETS) and v["counts"]["listed"] == len(rows)
    assert v["count_line"] == "" and v["due_line"] == "" and v["next_due_on"] is None and v["past_due"] is False
    assert OSI.fold_lines(v, rsi_period=14) == []


# ---------------------------------------------------------------------------
# B6 read (injected reader) + attach
# ---------------------------------------------------------------------------
class _Reader:
    def __init__(self, fn):
        self.fn, self.calls = fn, []

    def __call__(self, syms, today):
        self.calls.append((list(syms), today))
        return self.fn(list(syms), len(self.calls))


def _syms(n):
    return [f"S{i:03d}" for i in range(n)]


def _all(syms, i):
    return {s: {"status": "ok", "symbol": s} for s in syms}


def test_B6_healthy_read_is_one_call_and_nothing_asked_is_no_call():
    rd = _Reader(_all)
    syms = _syms(325)
    got = OSI.read(syms + ["s000", "", None], today=TODAY, reader=rd)
    assert len(rd.calls) == 1 and rd.calls[0][1] == TODAY and set(got) == set(syms)
    rd2 = _Reader(_all)
    assert OSI.read([], today=TODAY, reader=rd2) == {} and OSI.read([None, " "], today=TODAY, reader=rd2) == {}
    assert rd2.calls == []


@pytest.mark.parametrize("ans", ["raise", "list", "empty", "none", "non_dict_values"])
def test_B6_NEGATIVE_a_failed_first_read_is_none(ans):
    def fn(syms, i):
        if ans == "raise":
            raise RuntimeError("down")
        return {"list": [1], "empty": {}, "none": None, "non_dict_values": {s: 1 for s in syms}}[ans]
    assert OSI.read(_syms(5), today=TODAY, reader=_Reader(fn)) is None


def _w2_empty(then):
    w2 = set(_syms(325)[int(SR.MAP_MAX_SYMBOLS):])

    def fn(syms, i):
        if i == 1:
            return {s: {"status": "ok"} for s in syms if s not in w2}
        return then(syms, i)
    return fn


@pytest.mark.parametrize("then", ["no_canary", "raise", "none"])
def test_B6_NEGATIVE_an_empty_window_whose_canary_does_not_come_back_is_none(then):
    def t(syms, i):
        if then == "raise":
            raise RuntimeError("blip")
        if then == "none":
            return None
        return {}
    rd = _Reader(_w2_empty(t))
    assert OSI.read(_syms(325), today=TODAY, reader=rd) is None
    assert len(rd.calls) == 2 and rd.calls[1][0][0] == "S000"                  # the canary leads the re-ask


def test_B6_an_empty_window_whose_canary_comes_back_has_no_records():
    rd = _Reader(_w2_empty(lambda syms, i: {syms[0]: {"status": "ok"}}))
    got = OSI.read(_syms(325), today=TODAY, reader=rd)
    assert got is not None and len(got) == int(SR.MAP_MAX_SYMBOLS) and len(rd.calls) == 2


def test_B6_a_re_ask_that_returns_the_window_is_merged():
    rd = _Reader(_w2_empty(_all))
    got = OSI.read(_syms(325), today=TODAY, reader=rd)
    assert set(got) == set(_syms(325)) and len(rd.calls) == 2


def test_B6_a_full_window_is_re_asked_in_slices_that_fit_one_chunk():
    step = int(SR.MAP_MAX_SYMBOLS)
    syms = _syms(2 * step)
    w2 = set(syms[step:])
    rd = _Reader(lambda s, i: {x: {"status": "ok"} for x in s if i > 1 or x not in w2})
    got = OSI.read(syms, today=TODAY, reader=rd)
    assert set(got) == set(syms)
    re_asks = rd.calls[1:]
    assert len(re_asks) == 2 and all(len(c[0]) <= step and c[0][0] == "S000" for c in re_asks)
    assert [x for c in re_asks for x in c[0][1:]] == syms[step:]


def test_B6_attach_unread_and_hits():
    for bad in (None, [1], "x"):
        rows = [_row("A", si={"stale": 1}), _row("B")]
        meta = OSI.attach(rows, bad, today=TODAY)
        assert OSI.unread(meta) and all(r["si"] is None for r in rows) and meta["hits"] == frozenset()
    rows = [_row("A"), _row("B")]
    meta = OSI.attach(rows, {"OTHER": _blk()}, today=TODAY)
    assert OSI.unread(meta) and all(r["si"] is None for r in rows)
    # NEGATIVE: a lower-cased map key never matches
    rows = [_row("A")]
    assert OSI.unread(OSI.attach(rows, {"a": _blk()}, today=TODAY)) and rows[0]["si"] is None
    # a no_record block IS a hit: ready, that row blank
    rows = [_row("A"), _row("B")]
    meta = OSI.attach(rows, {"A": SR.si_block({"_id": "A", "symbol": "A"}, TODAY)}, today=TODAY)
    assert meta["state"] == "ready" and rows[0]["si"] is None and meta["hits"] == frozenset({"A"})
    assert OSI.view_block(rows, meta)["counts"]["no_record"] == 2
    assert not OSI.unread(None) and not OSI.unread({}) and not OSI.unread(meta)
    assert OSI.attach([], {}, today=TODAY)["state"] == "ready"


def test_B6_NEGATIVE_attach_never_reorders_or_drops_and_si_meta_never_reaches_a_payload(monkeypatch):
    rows = [_row(s, r) for s, r in (("Z", 30.0), ("A", 10.0), ("M", 20.0))]
    ids = [id(r) for r in rows]
    meta = OSI.attach(rows, {"Z": _blk(), "A": _blk()}, today=TODAY)
    assert [id(r) for r in rows] == ids and [r["symbol"] for r in rows] == ["Z", "A", "M"]
    assert isinstance(meta["hits"], frozenset)
    with pytest.raises(TypeError):
        json.dumps(meta)
    def _boom(blk, cut_pct):
        raise RuntimeError("bad block")
    monkeypatch.setattr(OSI, "cell", _boom)
    rows2 = [_row("A")]
    assert OSI.attach(rows2, {"A": _blk()}, today=TODAY)["state"] == "ready" and rows2[0]["si"] is None
    monkeypatch.undo()
    entry = {"session_iso": TODAY.isoformat(), "scan_meta": {}, "cohort_meta": {}, "reads": [], "held": [],
             "rows": [{**_row("A"), "is_etf": False, "liquid": True}], "_views": {}}
    entry["si_meta"] = OSI.attach(entry["rows"], {"A": _blk()}, today=TODAY)
    txt = json.dumps(OT.view(entry), allow_nan=False, ensure_ascii=False)
    assert "si_meta" not in txt and "hits" not in txt and '"dues"' not in txt


# ---------------------------------------------------------------------------
# B7 the REAL reader over a fake db
# ---------------------------------------------------------------------------
class _Boom(Exception):
    pass


class _Coll:
    def __init__(self, name, db):
        self.name, self.db = name, db

    def find(self, q, *a, **k):
        ids = list(q["_id"]["$in"]) if isinstance(q, dict) and isinstance(q.get("_id"), dict) else []
        self.db.calls.append((self.name, ids))
        n = sum(1 for c in self.db.calls if c[0] == self.name)
        if self.db.fail(self.name, n, ids):
            raise _Boom("find failed")
        if self.name == SIC.SI_COLL:
            return [_doc(s) for s in ids if self.db.has(s)]
        return []


class _DB:
    def __init__(self, fail=lambda n, i, ids: False, has=lambda s: True):
        self.fail, self.has, self.calls = fail, has, []

    def __getitem__(self, name):
        return _Coll(name, self)

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return _Coll(name, self)

    def si_finds(self):
        return [c for c in self.calls if c[0] == SIC.SI_COLL]


SYMS325 = [f"Q{i:03d}" for i in range(325)]


def _real(monkeypatch, db, syms=SYMS325):
    monkeypatch.setattr(SR.SIC, "_get_db", lambda: db)
    return OSI.read(syms, today=TODAY)


def test_B7_real_reader_healthy(monkeypatch):
    db = _DB()
    got = _real(monkeypatch, db)
    assert set(got) == set(SYMS325) and len(db.si_finds()) == 2
    assert all(len(c[1]) <= int(SR.MAP_MAX_SYMBOLS) for c in db.si_finds())


def test_B7_NEGATIVE_every_find_raises_is_none(monkeypatch):
    assert _real(monkeypatch, _DB(fail=lambda n, i, ids: n == SIC.SI_COLL)) is None


def test_B7_second_find_raising_once_is_healed(monkeypatch):
    db = _DB(fail=lambda n, i, ids: n == SIC.SI_COLL and i == 2)
    got = _real(monkeypatch, db)
    assert set(got) == set(SYMS325) and len(db.si_finds()) == 3


def test_B7_NEGATIVE_a_persistent_second_window_fault_is_none(monkeypatch):
    w2 = set(SYMS325[int(SR.MAP_MAX_SYMBOLS):])
    assert _real(monkeypatch, _DB(fail=lambda n, i, ids: n == SIC.SI_COLL and bool(w2 & set(ids)))) is None


def test_B7_a_second_window_with_no_docs_is_ready(monkeypatch):
    w2 = set(SYMS325[int(SR.MAP_MAX_SYMBOLS):])
    got = _real(monkeypatch, _DB(has=lambda s: s not in w2))
    assert len(got) == int(SR.MAP_MAX_SYMBOLS)
    rows = [_row(s) for s in SYMS325]
    assert OSI.attach(rows, got, today=TODAY)["state"] == "ready"


def test_B7_NEGATIVE_a_short_tail_with_no_doc_is_ready_not_a_fault(monkeypatch):
    step = int(SR.MAP_MAX_SYMBOLS)
    syms = SYMS325[:step + 1]
    got = _real(monkeypatch, _DB(has=lambda s: s != syms[-1]), syms=syms)
    assert got is not None and len(got) == step and syms[-1] not in got
    rows = [_row(s) for s in syms]
    meta = OSI.attach(rows, got, today=TODAY)
    assert meta["state"] == "ready" and rows[-1]["si"] is None


def test_B7_NEGATIVE_no_handle_is_none(monkeypatch):
    monkeypatch.setattr(SR.SIC, "_get_db", lambda: None)
    assert OSI.read(SYMS325, today=TODAY) is None


def test_B7_the_default_reader_is_high_si_and_its_windows_are_the_chunks(monkeypatch):
    from chart_maps.gajjala import high_si
    seen = []
    monkeypatch.setattr(high_si, "si_blocks", lambda syms, *, today: (seen.append((list(syms), today)),
                                                                      {s: {"x": 1} for s in syms})[1])
    assert set(OSI.read(["a", "B"], today=TODAY)) == {"A", "B"} and seen == [(["A", "B"], TODAY)]
    monkeypatch.undo()
    chunks = []
    monkeypatch.setattr(SR.SIC, "_get_db", lambda: object())
    monkeypatch.setattr(SR, "si_map", lambda syms, db=None, today=None: (chunks.append(list(syms)),
                                                                        {s: {"x": 1} for s in syms})[1])
    syms = [f"R{i:03d}" for i in range(450)]
    got = OSI.read(syms, today=TODAY)
    step = int(SR.MAP_MAX_SYMBOLS)
    assert len(got) == 450 and len(chunks) == 3 and all(len(c) <= step for c in chunks)
    assert chunks == [syms[i:i + step] for i in range(0, 450, step)]


# ---------------------------------------------------------------------------
# B8 words
# ---------------------------------------------------------------------------
def test_B8_words():
    rows, blocks = _mixed()
    _, v = _attach_view(rows, blocks)
    lines = OSI.fold_lines(v, rsi_period=OT.WILDER_PERIOD)
    assert len(lines) == 5
    words = list(HB.FORBIDDEN_WORDS) + [BANNED]
    for s in _served_strings(v, lines) + [OSI.fault_text(v["label"])]:
        low = s.lower()
        assert not any(w in low for w in words), s
        assert not re.search(r"\bbuy\b", low), s
        assert "squeez" not in low, s
        for n in re.findall(r"(\d+(?:\.\d+)?)\s*%", s):
            assert float(n) == v["cut_pct"], s
    assert OSI.DOC_PATH in OSI.RESEARCH_LINE
    doc = (ROOT / OSI.DOC_PATH).read_text(encoding="utf-8")
    assert "not a forecast" in doc and "shrank after publication" in doc
    assert not re.search(r"\d", OSI.RESEARCH_LINE.replace(OSI.DOC_PATH, ""))
    assert f"RSI-{OT.WILDER_PERIOD}" in lines[2] and f"{SR.FINRA_PUBLICATION_BDAYS} business days" in lines[0]
    assert "Gajjala" in lines[4] and "Display only" in lines[4] and "UNMEASURED" in lines[1]


def test_B8_view_line_prints_the_house_high_word(monkeypatch):
    rows, blocks = _mixed()
    _, v = _attach_view(rows, blocks)
    high = SR.TIER_WORDS[SR.TIER_HIGH]
    assert f"word {high} starts" in OSI.fold_lines(v, rsi_period=14)[2]
    monkeypatch.setitem(SR.TIER_WORDS, SR.TIER_HIGH, "Lofty")
    assert "word Lofty starts" in OSI.fold_lines(v, rsi_period=14)[2]


def test_B8_due_day_sentence_and_the_past_due_stale_sentence():
    _, on = _attach_view([_row("A")], {"A": _blk(today=DUE, basis={})}, today=DUE)
    assert on["past_due"] is False and on["next_due_on"] == DUE.isoformat()
    assert on["due_line"] == f" The next settlement ({on['next_settlement_date']}) is due in this app by {DUE}."
    assert OSI.fold_lines(on, rsi_period=14)[0].endswith(on["due_line"])
    blk = _blk(today=AFTER, basis={})
    _, late = _attach_view([_row("A")], {"A": blk}, today=AFTER)
    assert late["past_due"] is True and late["due_line"] == " STALE — " + blk["stale_reason"] + "."
    src = OSI.fold_lines(late, rsi_period=14)[0]
    assert "is due in this app by" not in src and "is due in this app by" not in late["due_line"]
    assert src.endswith(late["due_line"])


# ---------------------------------------------------------------------------
# B9 the frozen live fixture (16 names of the 12-09 capture)
# ---------------------------------------------------------------------------
def test_B9_frozen_live_fixture():
    assert OSI.cut() == BLOCKS["_meta"]["si_high_pct"]
    rows = _live_rows()
    assert len(rows) == 16
    for b in BLOCKS["blocks"].values():
        OSI.cell(b, OSI.cut())                                              # no raise
    meta, v = _attach_view(rows, BLOCKS["blocks"], today=date.fromisoformat(BLOCKS["_meta"]["today"]))
    by = {r["symbol"]: r for r in rows}
    assert v["state"] == "ready"
    assert v["order"] == ["BKV", "ABR", "CSIQ", "BKKT", "CVI", "HIMS", "SBET", "IMVT"]
    kept = [by[s] for s in v["order"]]
    assert {r["symbol"] for r in kept if r["si"]["unconfirmed"]} == {"BKV", "CVI", "IMVT"}
    assert {r["symbol"] for r in kept if r["si"]["contested"]} == {"SBET", "IMVT"}
    assert {r["symbol"] for r in kept if not r["si"]["checked"]} == {"BKKT", "CVI"}
    assert all(r["si"]["mark"] == OSI.MARK_FLOAT for r in kept if r["si"]["unconfirmed"] or r["si"]["contested"])
    for s in ("TFSL", "NIC", "JXN", "HHH"):
        assert OSI.bucket(by[s]) == "under", s
    assert "High" in by["HHH"]["si"]["chip"] and "HHH" not in v["order"]
    for s in ("CLBK", "SNEX"):
        assert OSI.bucket(by[s]) == "no_float" and by[s]["si"]["pct"] is None and s not in v["order"]
    assert BLOCKS["blocks"]["CLBK"]["pct_of_shares_out"] == 19.42
    assert OSI.bucket(by["HSDT"]) == "no_pct" and OSI.bucket(by["SOXL"]) == "not_oversold"
    assert v["count_line"] == ("8 of 16 listed names at or above 20% of float short · ⚠ 3 float unconfirmed · ⚠ 2 "
                               "float sources disagree · 2 share count not checked · left out: 4 under 20% · 1 not "
                               "tagged oversold · 2 no usable float · 1 no % on file · FINRA settlement 2026-11-13")
    assert v["next_settlement_date"] == "2026-11-30" and v["next_due_on"] == "2026-12-11" and not v["past_due"]
    cells = [r["si"] for r in rows if r["si"] is not None]
    assert all(set(c) == set(OSI.ROW_KEYS) for c in cells)
    json.dumps(v, allow_nan=False)
    json.dumps(cells, allow_nan=False)
    assert all(not (isinstance(c["pct"], float) and math.isnan(c["pct"])) for c in cells)
