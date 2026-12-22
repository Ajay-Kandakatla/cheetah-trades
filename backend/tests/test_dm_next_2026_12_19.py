"""⏭️ Next in line (2026-12-19, Ajay: "for 2 Yes") — chart_maps/dm_next.py, the extract and its pins.

The band split, the fail-closed verdict reader, the served sentences (every figure from the generated
extract, each line with its own n / span / level, the arrival control from MISS_MULT, the placebo), the
sessions texts and the block. Host-only pins tie the shipped extract field-for-field to the frozen study's
results.json (they skip in the image; spec §5 requires a host run with 0 skipped). Positive AND negative.
"""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import math
import random
import re
from pathlib import Path

import pytest

from chart_maps import dm_next as DN
from chart_maps import dual_momentum_tab as DMT

BACKEND = Path(__file__).resolve().parents[1]
SCRIPT = BACKEND / "scripts" / "dm_ahead_extract_2026_12_19.py"
STUDY = ("research", "2026-12-18_dm_ahead")
# the shipped extract, pinned (regenerate with the script, then update this pin)
EXTRACT_SHA256 = "730381af5fa2fcbbfe2ec192b4459a2bdceab64a8e0216c2628b6813bccd62cd"
BANNED = ("14 in 100", "41%", "35%", "1.44", "3.90", "1.26", "1,972", "3,944", "6,427", "99.77",
          "0.21%", "49 of 80", "2022-07-08", "2017-01-03", "81–160")
WORDING_BANNED = ("did not pay", "paid", "nothing measured", "just under the cut", " reach the list")


def _p(sym, rank, *, r12=50.0, name=None):
    return {"symbol": sym, "name": name if name is not None else f"{sym} Corp", "rank": rank,
            "return_12m": r12, "return_6m": 10.0, "return_3m": 5.0, "return_1m": 1.0, "score": 1.0}


def _picks(n):
    return [_p(f"S{i:03d}", i) for i in range(1, n + 1)]


def _strings(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for k, v in o.items():
            yield str(k)
            yield from _strings(v)
    elif isinstance(o, (list, tuple)):
        for v in o:
            yield from _strings(v)


def _script():
    spec = importlib.util.spec_from_file_location("dm_ahead_extract_2026_12_19", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _host(*parts, here=None) -> Path:
    """A file under the host's eod-audits/. Skips in the container (/app/tests/x.py has three parents) and
    when absent (the test_replays_playbook_2026_11_27 helper)."""
    here = Path(here) if here is not None else Path(__file__).resolve()
    if len(here.parents) <= 3:
        pytest.skip("not on the host tree (no eod-audits beside the repo)")
    p = here.parents[3].joinpath("eod-audits", *parts)
    if not p.is_file():
        pytest.skip(f"{p} not on this host")
    return p


def _extract() -> dict:
    return json.loads(DN.DATA_PATH.read_text(encoding="utf-8"))


def _write(tmp_path, doc, name="x.json") -> Path:
    p = tmp_path / name
    p.write_text(json.dumps(doc), encoding="utf-8")
    return p


def _v():
    v = DN.verdict()
    assert v is not None
    return v


# ── the band ─────────────────────────────────────────────────────────────────────────────────────────
def test_band_constants_and_split_300():
    assert DN.band(80) == (80, 240) and DN.miss_hi(80) == 160 and DN.engine_top_n(80) == 240
    assert DN.pool_n() == 80
    top, near = DN.split(_picks(300), 80)
    assert [p["rank"] for p in top] == list(range(1, 81))
    assert [p["rank"] for p in near] == list(range(81, 241))


def test_NEG_split_edges():
    assert DN.split(_picks(80), 80)[1] == []
    assert [p["rank"] for p in DN.split(_picks(81), 80)[1]] == [81]
    picks = _picks(80) + [_p("S001", 81), _p("DUP", 82), _p("dup", 83), _p("LOW", 80),
                         _p("HIGH", 241), _p("NONE", None), _p("NAN", float("nan")),
                         _p("BOOL", True), "junk", None, _p("", 84), _p("OK", 85)]
    top, near = DN.split(picks, 80)
    syms = [p["symbol"] for p in near]
    assert "S001" not in syms                                     # in the top -> never next in line
    assert syms == ["DUP", "OK"]                                  # duplicate kept once, junk dropped
    assert len(top) == 80


def test_split_sorts_by_rank_then_symbol():
    near_in = [_p("ZZZ", 90), _p("AAA", 90), _p("BBB", 82)]
    _, near = DN.split(_picks(80) + near_in, 80)
    assert [(p["rank"], p["symbol"]) for p in near] == [(82, "BBB"), (90, "AAA"), (90, "ZZZ")]


# ── the block ────────────────────────────────────────────────────────────────────────────────────────
KEYS = ["kind", "is_signal", "lo", "hi", "n", "first_rank", "last_rank", "headline", "lines", "limits",
        "sessions_note", "columns", "rows", "sessions", "study",
        "top_rows", "top_divider", "band_divider"]   # 2026-12-22 ranks 1..80 above the band
ROW_KEYS = ["symbol", "name", "href", "rank", "rank_text", "return_12m", "return_12m_text",
            "sessions", "sessions_text"]


def test_block_shape_order_and_texts():
    near = [_p(f"N{r}", r, r12=r / 3.0) for r in range(81, 101)]
    random.Random(7).shuffle(near)
    b = DN.block(near, pool=80, href_fn=lambda s: f"/sepa/{s}?tab=supply")
    assert list(b) == KEYS
    assert b["kind"] == DN.KIND and b["is_signal"] is False and (b["lo"], b["hi"]) == (80, 240)
    assert [r["rank"] for r in b["rows"]] == list(range(81, 101))
    assert b["n"] == 20 and b["first_rank"] == 81 and b["last_rank"] == 100
    for r in b["rows"]:
        assert list(r) == ROW_KEYS
        assert r["rank_text"] == f"#{r['rank']}"
        assert r["return_12m_text"] == DMT._pct(r["rank"] / 3.0)
        assert r["href"] == f"/sepa/{r['symbol']}?tab=supply"
        assert r["sessions"] is None and r["sessions_text"] == "—"
    assert [c["key"] for c in b["columns"]] == ["rank", "symbol", "return_12m", "sessions"]
    assert b["study"]["id"] == DN.STUDY_ID and b["study"]["doc"] == DN.STUDY_DOC
    assert b["study"]["sha256"] == _extract()["source_sha256"]
    json.dumps(b, allow_nan=False)


def test_NEG_block_none_cases_and_junk():
    v = _v()
    assert DN.block([], pool=80) is None
    assert DN.block([_p("X", 81)], pool=80, verdict_fn=lambda: None) is None
    assert DN.block([_p("X", 81)], pool=80, verdict_fn=lambda: dict(v, top_n=60)) is None
    assert DN.block([_p("X", 81)], pool=60) is None               # the study's band is not this band
    assert DN.block([_p("X", 41)], pool=40, verdict_fn=lambda: v) is None   # out of band for pool 80 too

    def boom(s):
        raise RuntimeError("x")

    b = DN.block([_p("A", 81, r12=float("nan")), _p("B", 82, r12=float("inf"))], pool=80, href_fn=boom)
    assert b is not None
    assert all(r["href"] is None for r in b["rows"])
    assert [r["return_12m"] for r in b["rows"]] == [None, None]
    assert [r["return_12m_text"] for r in b["rows"]] == ["—", "—"]
    json.dumps(b, allow_nan=False)
    b = DN.block([_p("A", 81, name="")], pool=80)
    assert b["rows"][0]["name"] == "A"


# ── the verdict reader (fail closed) ─────────────────────────────────────────────────────────────────
def test_verdict_reads_every_field():
    v = _v()
    doc = _extract()
    assert set(v) == set(DN.VERDICT_PATHS) | {"source_sha256"}
    assert len(DN.VERDICT_PATHS) == 45
    for name in DN.VERDICT_PATHS:
        assert v[name] == doc["fields"][name]["value"]


def _mutated(mut):
    doc = _extract()
    mut(doc)
    return doc


def _set(name, value):
    def m(doc):
        doc["fields"][name]["value"] = value
    return m


NEG_CASES = {
    "wrong_study": lambda d: d.update(study="other"),
    "missing_field": lambda d: d["fields"].pop("arr_n"),
    "changed_path": lambda d: d["fields"]["reach_rate"].update(path=["q1", "near", "precision_63"]),
    "word_edge": _set("arr_word", "EDGE"),
    "fwd_word_edge": _set("fwd_word_stage2", "EDGE"),
    "arr_span_full": _set("arr_span", "full"),
    "fwd_span_full": _set("fwd_span_dryup", "full"),
    "band_word": _set("band_word", "NULL"),
    "numbers_only_false": _set("reach_numbers_only", False),
    "origin_n": _set("origin_n", 3),
    "horizon_63": _set("horizon", 63),
    "left_out_missing": _set("left_out", [{"cell": "q1.fwd.tt.21", "why": "x"}]),
    "non_finite": _set("arr_xn", float("inf")),
    "level_0": _set("level", 0),
    "level_100": _set("level", 100),
    "level_nan": _set("level", float("nan")),
    "arr_n_0": _set("arr_n", 0),
    "today_not_date": _set("today_as_of", "yesterday-ish"),
    "bad_sha": lambda d: d.update(source_sha256="abc"),
    "bool_number": _set("reach_fired", True),
}


@pytest.mark.parametrize("case", sorted(NEG_CASES))
def test_NEG_verdict_each_refusal(tmp_path, case):
    assert DN.verdict(_write(tmp_path, _extract(), "ok.json")) is not None      # the control passes
    assert DN.verdict(_write(tmp_path, _mutated(NEG_CASES[case]), f"{case}.json")) is None


def test_NEG_verdict_missing_and_corrupt(tmp_path):
    assert DN.verdict(tmp_path / "absent.json") is None
    p = tmp_path / "corrupt.json"
    p.write_text("{not json", encoding="utf-8")
    assert DN.verdict(p) is None
    p.write_text("[]", encoding="utf-8")
    assert DN.verdict(p) is None


# ── the sentences ────────────────────────────────────────────────────────────────────────────────────
def _served(b):
    return [b["headline"], *b["lines"], b["limits"], b["sessions_note"]]


def test_sentences_every_figure_from_the_extract():
    v = _v()
    b = DN.block([_p(f"N{r}", r) for r in range(81, 241)], pool=80)
    h, (l0, l1, l2, l3), lim = b["headline"], b["lines"], b["limits"]
    reach = round(100 * v["reach_rate"])
    assert h.startswith(DN.MARK) and "160 names in ranks 81–240" in h
    assert f"about {reach} in 100 reached the list within a month" in h
    assert "not a signal" in h and "reached" in h and f"none of the {len(DN.FWD_READS)} reads" in h
    span = f"{v['verdict_from']} → {v['verdict_to']}"
    lvl = f"{float(v['level']):.2f}%"
    # line 0: its own n (name-days, dates) and span
    assert f"{v['reach_fired']:,} name-days" in l0 and f"on {v['reach_dates']} monthly dates" in l0
    assert span in l0 and f"({v['horizon']} sessions)" in l0 and "no interval" in l0
    # line 1: its own n and the full history span
    assert f"of {v['arrivals']:,} arrivals" in l1
    assert f"prices {v['panel_first']} → {v['panel_last']}" in l1
    assert f"{round(100 * v['origin_near'])}% sat in ranks 81–240" in l1
    assert f"{round(100 * v['origin_not_on_scan'])}% were not on the scan" in l1
    # line 2: n range, span, level, every read label
    ns = [v[f"fwd_n_{r}"] for r, _ in DN.FWD_READS]
    assert f"{min(ns):,} to {max(ns):,} trades each" in l2 and span in l2 and lvl in l2
    for _, lbl in DN.FWD_READS + DN.FWD_LEFT_OUT:
        assert lbl in l2
    # line 3: the control band from MISS_MULT, interval at its level, n, span, placebo
    assert f"ranks 81–{DN.miss_hi(80)}" in l3
    assert f"{float(v['arr_xn']):+.2f}% a trade" in l3
    assert f"({float(v['arr_ci_lo']):+.2f}% to {float(v['arr_ci_hi']):+.2f}% at {lvl}" in l3
    assert f"{v['arr_n']:,} trades" in l3 and span in l3
    assert f"Against random names on the scan: {float(v['arr_vs_random']):+.2f}%" in l3
    # limits
    assert "not measured" in lim and "reason to buy" in lim and DN.STUDY_DOC in lim
    assert f"on {v['today_as_of'][:10]} its top {v['top_n']}" in lim
    assert f"{v['parity_overlap']} of {v['served_top80']}" in lim
    assert f"arrival control (ranks 81–{DN.miss_hi(80)})" in lim


def test_NEG_wording():
    b = DN.block([_p("A", 81)], pool=80)
    notes = [DN.sessions_note(s, pool=80) for s in (
        {"available": True, "asof": "2026-12-18", "since": "2026-12-16"},
        {"available": False, "reason": "no_record"},
        {"available": False, "reason": "missed", "asof": "2026-12-17"}, None)]
    for s in _served(b) + notes + list(_strings(b)):
        for w in WORDING_BANNED:
            assert w not in s, (w, s)
        assert not re.search("bounc", s, re.I)
        assert "NaN" not in s and "None" not in s and "[object" not in s


# ── sessions ─────────────────────────────────────────────────────────────────────────────────────────
def _streak(**kw):
    s = {"available": True, "reason": None, "sessions": {}, "capped": [], "asof": "2026-12-18",
         "since": "2026-12-10"}
    s.update(kw)
    return s


def test_sessions_counts_to_texts():
    near = [_p("A", 81), _p("B", 82), _p("C", 83), _p("D", 84)]
    b = DN.block(near, pool=80, streak=_streak(sessions={"A": 3, "B": 0, "C": 252}, capped=["C"]))
    got = {r["symbol"]: (r["sessions"], r["sessions_text"]) for r in b["rows"]}
    assert got == {"A": (3, "3"), "B": (0, "0"), "C": (252, "252+"), "D": (0, "0")}
    assert b["sessions"] == {"available": True, "asof": "2026-12-18", "since": "2026-12-10"}
    assert "through Fri 12-18, counted since Thu 12-10" in b["sessions_note"]


def test_sessions_notes_by_reason():
    assert DN.sessions_note(_streak(), pool=80).startswith("Sessions here = closes in a row in ranks 81–240")
    assert "no close recorded yet" in DN.sessions_note({"available": False, "reason": "no_record"}, pool=80)
    m = DN.sessions_note({"available": False, "reason": "missed", "asof": "2026-12-17"}, pool=80)
    assert "a close was not recorded (last record Thu 12-17)" in m
    other = "Sessions here could not be read this time."
    for s in (None, {"available": False, "reason": "store_unavailable"},
              {"available": False, "reason": "read_failed"}, "junk"):
        assert DN.sessions_note(s, pool=80) == other


def test_NEG_sessions_junk():
    near = [_p("A", 81), _p("B", 82), _p("C", 83), _p("D", 84)]
    for st in (None, {"available": False, "reason": "no_record", "sessions": {"A": 3}}):
        b = DN.block(near, pool=80, streak=st)
        assert all(r["sessions"] is None and r["sessions_text"] == "—" for r in b["rows"])
        assert b["sessions"] == {"available": False, "asof": None, "since": None}
    b = DN.block(near, pool=80, streak=_streak(sessions={"A": -1, "B": True, "C": float("nan"),
                                                          "D": "4"}))
    assert all(r["sessions"] is None and r["sessions_text"] == "—" for r in b["rows"])
    json.dumps(b, allow_nan=False)


# ── guards ───────────────────────────────────────────────────────────────────────────────────────────
def test_SOURCE_GUARD_no_typed_figure_and_constants_once():
    src = (BACKEND / "chart_maps" / "dm_next.py").read_text(encoding="utf-8")
    for s in BANNED:
        assert s not in src, s
    assert src.count("NEAR_MULT = 3") == 1 and src.count("MISS_MULT = 2") == 1


def test_PIN_shipped_extract_sha():
    assert hashlib.sha256(DN.DATA_PATH.read_bytes()).hexdigest() == EXTRACT_SHA256


def test_PIN_host_fields_equal_results(tmp_path):
    res_path = _host(*STUDY, "results.json")
    raw = res_path.read_bytes()
    results = json.loads(raw)
    mod = _script()
    doc = _extract()
    assert doc["source_sha256"] == hashlib.sha256(raw).hexdigest()
    assert doc["source"] == DN.RESULTS_REL and doc["study"] == results["study"] == DN.STUDY_ID
    assert set(doc["fields"]) == set(DN.VERDICT_PATHS)
    for name, path in DN.VERDICT_PATHS.items():
        assert doc["fields"][name]["path"] == list(path)
        assert doc["fields"][name]["value"] == mod.walk(results, path), name
    fam = {c for c in results["family"] if c.startswith("q1.fwd.")}
    assert fam == {f"q1.fwd.{r}.{DN.HORIZON}" for r, _ in DN.FWD_READS}
    left = {x["cell"] for x in results["cells_left_out"] if x["cell"].startswith("q1.fwd.")}
    assert left == {f"q1.fwd.{r}.{DN.HORIZON}" for r, _ in DN.FWD_LEFT_OUT}
    assert results["q2"]["arr"]["vs_random_21"] == doc["fields"]["arr_vs_random"]["value"]
    assert mod.dumps(mod.build(results, hashlib.sha256(raw).hexdigest())).encode("utf-8") == \
        DN.DATA_PATH.read_bytes()


def test_PIN_host_band_constants_equal_the_study():
    tree = ast.parse(_host(*STUDY, "dm_const.py").read_text(encoding="utf-8"))
    got = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1 \
                and isinstance(node.targets[0], ast.Name) and isinstance(node.value, ast.Constant):
            got[node.targets[0].id] = node.value.value
    assert got["NEAR_MULT"] == DN.NEAR_MULT and got["MISS_MULT"] == DN.MISS_MULT


def test_NEG_host_helper_skips_on_a_shallow_path():
    with pytest.raises(pytest.skip.Exception):
        _host(*STUDY, "results.json", here=Path("/app/tests/x.py"))
    with pytest.raises(pytest.skip.Exception):
        _host("nope", "absent.json")


DOCS = ("docs/research/dm_ahead_2026_12_18.md",
        "docs/chart_maps/dual_momentum_next_in_line_2026_12_19.md")


@pytest.mark.parametrize("rel", DOCS)
def test_DOCS_GUARD_no_typed_figure(rel):
    p = BACKEND.parent / rel
    if not p.is_file():
        pytest.skip(f"{rel} not in this tree")
    txt = p.read_text(encoding="utf-8")
    for s in BANNED:
        assert s not in txt, (rel, s)


def test_DOCS_GUARD_research_note_names_every_key():
    p = BACKEND.parent / DOCS[0]
    if not p.is_file():
        pytest.skip(f"{DOCS[0]} not in this tree")
    txt = p.read_text(encoding="utf-8")
    missing = [k for k in DN.VERDICT_PATHS if f"`{k}`" not in txt]
    assert not missing, missing


def test_extract_values_are_json_clean():
    v = _v()
    json.dumps(v, allow_nan=False)
    assert all(not (isinstance(x, float) and not math.isfinite(x)) for x in v.values())
