"""🎯 GG's own entry on the 👀 Watch card — the SEAM: the golden through the real `payload.build`, the ON/OFF key-for-key
diff, the strings that must agree across BE ↔ FE, and the probe's read-only / interval helpers (spec ggentry rev 2 §4.5,
package `seam`, 2026-12-02).

Ajay 2026-12-02 ~11:50 ET, verbatim: "Like stem for example looks really good  to enter but pull back is what GG rules
say.. Show me GG based entry atleast / So I stay away".

The golden `frontend/src/lib/__fixtures__/ggwGgEntry.golden.json` is written by
`python -m scripts.watch_gg_entry_probe_2026_12_02 --fixture --write` (seven names, in-memory stores, no Mongo). The FE
board test reads the SAME file. NEGATIVES: the two names without a block carry no key and no line; ON False is the
board of before byte for byte outside the two allowed paths; the five pre-existing goldens carry no `gg_entry` key and
no GG line; no pick that is not an entry look has a green line or an "entry" label; the patch set is restored even on
a raise; the measure wrapper refuses every write. No git call anywhere (C9b).
"""
from __future__ import annotations

import functools
import json
import math
import os
import re
from pathlib import Path

import pytest

from chart_maps.gajjala import tab as GT
from chart_maps.gajjala import store as GST
from chart_maps.gajjala_watch import gg_entry as GE
from chart_maps.gajjala_watch import payload as PL
from chart_maps.gajjala_watch import tags as TG
from scripts import watch_gg_entry_probe_2026_12_02 as PROBE

ROOT = Path(__file__).resolve().parents[2]
GOLD = ROOT / "frontend" / "src" / "lib" / "__fixtures__" / "ggwGgEntry.golden.json"
CHART_MAPS_TS = ROOT / "frontend" / "src" / "lib" / "chartMaps.ts"
OLD_GOLDENS = ("ggwAllRules", "ggwAllRules90", "ggwRunRoster", "ggwSetupBlock", "ggwSiSsr")
WITH_BLOCK = ("STEM", "SRTM", "KFLY", "OMH", "TWOP")
NO_BLOCK = ("INVD", "NORD")


def _strict(txt):
    def refuse(tok):
        raise ValueError(f"non-JSON constant {tok}")
    return json.loads(txt, parse_constant=refuse)


@functools.lru_cache(maxsize=None)
def _built(on: bool) -> str:
    return json.dumps(PROBE.fixture_payload(on), ensure_ascii=False, allow_nan=False, sort_keys=True)


def fresh(on: bool = True) -> dict:
    return json.loads(_built(on))


@pytest.fixture(scope="module")
def gold() -> dict:
    return _strict(GOLD.read_text(encoding="utf-8"))


def rows(out) -> dict:
    return {r["symbol"]: r for r in out["rows"]}


def gg_lines(r) -> list:
    return [ln for f in r.get("frames") or [] for ln in (f.get("tile") or {}).get("lines") or []
            if ln.get("src") == GE.LINE_SRC]


def keys_named(obj, name) -> int:
    if isinstance(obj, dict):
        return (name in obj) + sum(keys_named(v, name) for v in obj.values())
    if isinstance(obj, list):
        return sum(keys_named(v, name) for v in obj)
    return 0


def lines_with_src(obj, src) -> int:
    if isinstance(obj, dict):
        return (obj.get("src") == src and "price" in obj) + sum(lines_with_src(v, src) for v in obj.values())
    if isinstance(obj, list):
        return sum(lines_with_src(v, src) for v in obj)
    return 0


# ── the golden is a fresh build ─────────────────────────────────────────────────────────────────────────────────────
def test_golden_equals_a_fresh_build(gold):
    assert gold == fresh(True)
    assert gold["state"] == "ok" and gold["in_window"] is True and gold["session"] == PROBE.FIXTURE_SESSION.isoformat()
    assert [r["symbol"] for r in gold["rows"]] == [s for s, _r, _l in PROBE.fixture_names()]
    assert PROBE.fixture_check(gold) == []


def test_golden_is_nan_free_and_strict_json():
    txt = GOLD.read_text(encoding="utf-8")
    _strict(txt)
    assert not re.search(r"\bNaN\b|\bInfinity\b", txt)


# ── the strings that must agree across the seam (T11) ──────────────────────────────────────────────────────────────
def test_seam_row_key_and_module_name():
    assert PL.GG_ENTRY_KEY == GE.ROW_KEY == "gg_entry"
    assert PL.GG_ENTRY_MODULE == GE.__name__


def test_seam_tones_are_members_of_the_frontend_union():
    src = CHART_MAPS_TS.read_text(encoding="utf-8")
    code = "\n".join(ln for ln in src.splitlines() if not ln.lstrip().startswith("//"))
    m = re.search(r"export type CmLineTone\s*=([^;]+);", code)
    assert m, "CmLineTone union not found"
    union = set(re.findall(r"'([a-z_0-9]+)'", m.group(1)))
    assert {GE.TONE_ENTRY, GE.TONE_LEVEL, GE.TONE_STOP} <= union
    cm = re.search(r"export type CmLine = \{(.+?)\n\};", src, re.S)
    assert cm and re.search(r"\bctx\?\s*:\s*boolean", cm.group(1)), "CmLine.ctx missing"


def test_golden_line_tones_both_looks_and_stop(gold):
    trig = [ln for r in gold["rows"] for ln in gg_lines(r) if ln["kind"] == "trigger"]
    stop = [ln for r in gold["rows"] for ln in gg_lines(r) if ln["kind"] == "stop"]
    assert {ln["tone"] for ln in trig} == {GE.TONE_ENTRY, GE.TONE_LEVEL}
    assert stop and {ln["tone"] for ln in stop} == {GE.TONE_STOP}
    assert all(set(ln) >= {"price", "label", "tone", "text", "src", "setup", "kind"} for ln in trig + stop)


def test_ctx_only_on_the_second_pair_of_the_two_pair_name(gold):
    for sym, r in rows(gold).items():
        ctx = [ln for ln in gg_lines(r) if "ctx" in ln]
        if sym != "TWOP":
            assert ctx == [], sym
    two = rows(gold)["TWOP"]
    second = rows(gold)["TWOP"][GE.ROW_KEY]["items"][1]["setup"]
    for f in two["frames"]:
        ls = [ln for ln in f["tile"]["lines"] if ln.get("src") == GE.LINE_SRC]
        assert [ln.get("ctx") for ln in ls] == [None, None, True, True]
        assert {ln["setup"] for ln in ls if ln.get("ctx")} == {second}


def test_every_frame_with_bars_carries_the_same_lines(gold):
    for sym in WITH_BLOCK:
        r = rows(gold)[sym]
        per = [[(ln["price"], ln["label"], ln["tone"]) for ln in f["tile"]["lines"]] for f in r["frames"]]
        assert len(per) == len(r["frames"]) == 3 and per[0] and all(p == per[0] for p in per), sym


def test_the_rows_say_what_the_engine_says(gold):
    rs = rows(gold)
    want = {"STEM": ("broke", "warn", "over"), "SRTM": ("partial", "plain", "under"),
            "KFLY": ("entry", "entry", "under"), "OMH": ("under_stop", "warn", "under"),
            "TWOP": ("broke", "warn", "over")}
    for sym, (state, tone, side) in want.items():
        b = rs[sym][GE.ROW_KEY]
        assert (b["state"], b["tone"], b["side"]) == (state, tone, side), sym
        assert b["title"] == b["text"] and set(b) == set(GE.ROW_KEYS), sym
    assert rs["STEM"][GE.ROW_KEY]["text"].endswith(GE.WORDS["wait"])
    two = rs["TWOP"][GE.ROW_KEY]
    assert two["text"].endswith(GE.WORDS["pullback_ref"].format(glyph=GE.glyph("kiss_fly"),
                                                                 trigger=two["items"][1]["trigger_text"]))
    # the face word leads with the row's OWN served tags pill (one find apart — the same state here)
    reads = {s: st for s, st, _l in PROBE.fixture_names()}
    for sym in WITH_BLOCK:
        b, tags = rs[sym][GE.ROW_KEY], rs[sym]["tags"]
        for it in b["items"]:
            tag = next(t for t in tags["setups"] if t["setup"] == it["setup"])
            read = reads[sym][it["setup"]]
            assert tag["state"] == read["state"] == it["state"], sym
            assert it["state_text"] + GE.SEP + GT.UNMEASURED == tag["state_label"], sym
            assert it["state_text"] == GE.state_words(read, tag) == GE.state_words(read), sym
        head = GE.split_words(b["items"][0]["state_text"])[0]
        assert head in b["text"], sym


def test_lines_equal_the_engine_tile_lines(gold):
    for sym, setups, _last in PROBE.fixture_names():
        if sym in NO_BLOCK:
            continue
        r = rows(gold)[sym]
        for it in r[GE.ROW_KEY]["items"]:
            own = [ln for ln in r["frames"][0]["tile"]["lines"] if ln["setup"] == it["setup"]]
            eng = GT._tile_lines(setups[it["setup"]])
            assert [(ln["price"], ln["text"]) for ln in own] == [(e["price"], e["text"]) for e in eng], sym
            assert it["plan"] == GT.plan_text(setups[it["setup"]])


# ── the key-for-key diff (ON vs OFF) ────────────────────────────────────────────────────────────────────────────────
def test_on_off_diff_only_the_two_paths():
    off, on = fresh(False), fresh(True)
    paths = PROBE.diff_paths(off, on)
    assert paths, "ON must differ from OFF"
    assert sorted({PROBE.generic_path(p) for p in paths}) == ["rows[i].frames[j].tile.lines", "rows[i].gg_entry"]
    for p in paths:
        assert re.fullmatch(r"rows\[\d+\]\.(gg_entry|frames\[\d+\]\.tile\.lines)", p), p
    ro, rn = rows(off), rows(on)
    for sym in NO_BLOCK:
        assert ro[sym] == rn[sym], sym
    assert {k: v for k, v in off.items() if k != "rows"} == {k: v for k, v in on.items() if k != "rows"}


def test_NEGATIVE_off_build_has_no_key_and_no_line():
    off = fresh(False)
    assert keys_named(off["rows"], GE.ROW_KEY) == 0
    assert all(f["tile"]["lines"] == [] for r in off["rows"] for f in r["frames"])


def test_NEGATIVE_names_without_a_block(gold):
    for sym in NO_BLOCK:
        r = rows(gold)[sym]
        assert r["state"] == "ok" and GE.ROW_KEY not in r, sym
        assert all(f["tile"]["lines"] == [] for f in r["frames"]), sym
    assert rows(gold)["INVD"]["tags"] is None                    # an invalid read is not carded


# ── [C1] no pick that is not an entry look reads as one ────────────────────────────────────────────────────────────
def test_NEGATIVE_partial_no_break_leads_with_partial_and_a_grey_line(gold):
    b = rows(gold)["SRTM"][GE.ROW_KEY]
    assert b["text"].startswith(GE.glyph("reversal_squeeze") + " partial")
    trig = [ln for ln in gg_lines(rows(gold)["SRTM"]) if ln["kind"] == "trigger"]
    assert trig and {ln["tone"] for ln in trig} == {GE.TONE_LEVEL}


def test_NEGATIVE_no_green_line_or_entry_label_without_an_entry_look(gold):
    """Per PICK (matched by `setup`): a pick whose `entry` is false has no `gg_enter` line and no label holding
    "entry"; a single-pick card whose items[0].entry is false has no `gg_enter` line at all."""
    seen_false = 0
    for sym in WITH_BLOCK:
        r = rows(gold)[sym]
        items = r[GE.ROW_KEY]["items"]
        for it in items:
            own = [ln for ln in gg_lines(r) if ln["setup"] == it["setup"]]
            if not it["entry"]:
                seen_false += 1
                assert all(ln["tone"] != GE.TONE_ENTRY for ln in own), (sym, it["setup"])
                assert all("entry" not in ln["label"].lower() for ln in own), (sym, it["setup"])
            else:
                assert any(ln["tone"] == GE.TONE_ENTRY for ln in own), (sym, it["setup"])
        if len(items) == 1 and not items[0]["entry"]:
            assert all(ln["tone"] != GE.TONE_ENTRY for ln in gg_lines(r)), sym
    assert seen_false >= 4


def test_NEGATIVE_under_stop_never_says_under_his_trigger(gold):
    b = rows(gold)["OMH"][GE.ROW_KEY]
    assert "under GG's stop" in b["text"] and GE.WORDS["noun_trigger"] not in b["text"]


# ── [C9b] the five pre-existing goldens carry nothing of this build ────────────────────────────────────────────────
@pytest.mark.parametrize("name", OLD_GOLDENS)
def test_NEGATIVE_old_goldens_hold_no_gg_entry(name):
    path = GOLD.parent / f"{name}.golden.json"
    obj = _strict(path.read_text(encoding="utf-8"))
    assert keys_named(obj, GE.ROW_KEY) == 0
    assert lines_with_src(obj, GE.LINE_SRC) == 0


def test_NEGATIVE_no_git_call_in_this_package():
    for p in (Path(__file__), Path(PROBE.__file__)):
        src = p.read_text(encoding="utf-8")
        assert ("sub" + "process") not in src and ("git " + "diff") not in src and ("git " + "status") not in src, p.name


# ── the probe's helpers ─────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_patches_are_restored_even_on_a_raise():
    before = (GE._store, TG._store, GE.ON, GST._coll, PL.aplus_section, PL._float_section, PL._levels_section,
              PL._broker_section, PL._sections, PL.rules_section, PL.runners_section)
    from chart_maps.gajjala import bar_close as BC
    from chart_maps.gajjala_watch import constants as C
    env_keys = tuple(PROBE.FIXTURE_ENV(C, BC))
    env_before = {k: os.environ.get(k) for k in env_keys}
    with pytest.raises(RuntimeError):
        with PROBE.patched(object(), on=not GE.ON):
            assert GE.ON is not before[2]
            assert {k: os.environ.get(k) for k in env_keys} == PROBE.FIXTURE_ENV(C, BC)
            raise RuntimeError("boom")
    after = (GE._store, TG._store, GE.ON, GST._coll, PL.aplus_section, PL._float_section, PL._levels_section,
             PL._broker_section, PL._sections, PL.rules_section, PL.runners_section)
    assert after == before
    assert {k: os.environ.get(k) for k in env_keys} == env_before


def test_NEGATIVE_measure_wrapper_refuses_every_write_and_counts_reads():
    counts = {}
    db = PROBE.ReadOnlyDb({"c": PROBE.Coll([{"_id": 1, "a": 2}])}, counts)
    assert db["c"].find({"a": 2}) == [{"_id": 1, "a": 2}] and db["c"].find_one({"_id": 1})["a"] == 2
    assert counts == {"c": 2}
    for w in PROBE.WRITES:
        with pytest.raises(RuntimeError):
            getattr(db["c"], w)({"_id": 1})


def test_boot_interval_is_seeded_and_brackets_the_median():
    xs = [1.0, 2.0, 3.0, 4.0, 100.0, 2.5, 3.5]
    a, b = PROBE.boot_median_ci(xs), PROBE.boot_median_ci(xs)
    assert a == b and a[1] <= a[0] <= a[2]
    assert PROBE.boot_median_ci([0.0] * 20) == (0.0, 0.0, 0.0)
    assert PROBE.boot_median_ci([]) == (None, None, None)


def test_diff_paths_reports_one_sided_keys_lengths_and_leaves():
    assert PROBE.diff_paths({"a": 1}, {"a": 1}) == []
    assert PROBE.diff_paths({"a": 1}, {"a": 1, "b": 2}) == ["b"]
    assert PROBE.diff_paths({"a": [1, 2]}, {"a": [1]}) == ["a"]
    assert PROBE.diff_paths({"a": [{"x": 1}]}, {"a": [{"x": 2}]}) == ["a[0].x"]
    assert PROBE.generic_path("rows[3].frames[2].tile.lines") == "rows[i].frames[j].tile.lines"


def test_coverage_counts_on_the_golden(gold):
    docs = {}
    for sym, setups, _l in PROBE.fixture_names():
        if setups is not None:
            docs[sym] = {"symbol": sym, "at": None, "setups": setups}
    cov = PROBE.coverage(gold, docs, PROBE.FIXTURE_NOW, False)
    assert cov["names"] == 7 and cov["with a read"] == 6 and cov["fresh"] == 6 and cov["with a block"] == 5
    assert cov["pairs per card"] == {1: 4, 2: 1}
    assert cov["entry looks"] == 2 and cov["under-stop"] == 1 and cov["reads with no stop"] == 0
    assert cov["lines outside one series-height (per frame)"] == {}
    assert cov["longest text (characters)"] == max(len(rows(gold)[s][GE.ROW_KEY]["text"]) for s in WITH_BLOCK)
    assert all(isinstance(v, (int, dict)) and not (isinstance(v, float) and math.isnan(v)) for v in cov.values())


def test_NEGATIVE_golden_regen_switch_is_not_set():
    assert os.environ.get("GGW_GOLDEN_WRITE") != "1"
