"""SEPA Short Term WP-1 Core: the definitions module, the bars, the generated doc (spec sepa_short_term v2.1 §4
parity, §5.2 bars and time, WP-1). Negative cases are mandatory (Rule #6): unknown is never a fail, a developing bar
is never complete, nothing can look ahead, a house number that drifts from its live source fails.
"""
from __future__ import annotations

import ast
import importlib.util
import inspect
import json
import os
import re
import subprocess
import sys
import unicodedata
from datetime import date, timedelta
from pathlib import Path

import pytest

from tests import _sst_fixtures as FX

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
DOC = REPO / "docs" / "sepa" / "short_term_rules.md"
DOC_SCRIPT = REPO / "scripts" / "sst_rules_doc.py"
BOOKS = Path(os.environ.get("SST_BOOKS_JSONL") or (BACKEND / "books" / "extracted_books.jsonl"))
V21_ID = "8x5KrPGtkNc"

SPEC_IDS = {"SST-PP", "SST-CH-LOW", "SST-CH-MID", "SST-CH-HANDLE", "SST-5W", "SST-MO", "SST-S1M", "SST-S5M",
            "SST-S5W", "SST-BT", "SST-F1", "SST-F2", "SST-F3", "SST-F4", "SST-F5", "SST-F6", "SST-REGIME"}
SHARED_IDS = {"SST-STATE", "SST-CONTRACTION"}
DETECTOR_FILES = [BACKEND / "sepa" / "short_term" / f"{m}.py" for m in
                  ("power_play_book", "cheat_book", "contraction", "screens", "cross")] + [
                  BACKEND / "sepa" / "broken_trend.py"]

# spec §4: none of these may carry a BOOK or VIDEO label (his answer 2026-12-24 adds the last three).
MUST_BE_UNMEASURED = [
    ("SST-BT", "ma_fast_sessions"), ("SST-5W", "total_range_max_pct"), ("SST-MO", "contraction_max_mult"),
    ("SST-PP", "flag_zone_pct"), ("SST-PP", "flag_window_sessions"), ("SST-PP", "flag_search_back_sessions"),
    ("SST-STATE", "cross_lookback_sessions"), ("SST-CH-MID", "pause_min_sessions"),
    ("SST-CH-MID", "pause_max_sessions"), ("SST-CH-MID", "rally_min_recovered_frac"),
    ("SST-CONTRACTION", "swing_sessions"), ("SST-CONTRACTION", "min_bars"), ("SST-CONTRACTION", "min_pullbacks"),
    ("SST-PP", "run_vol_min_mult"), ("SST-PP", "run_vol_first_sessions"),
    ("SST-F1", "tripwire_a_sessions"), ("SST-F1", "tripwire_a_range_max_pct"), ("SST-F1", "tripwire_b_lookback_sessions"),
    ("SST-F1", "tripwire_b_min_sessions"), ("SST-F1", "tripwire_b_range_max_pct"),
    ("SST-F2", "ext_max_r"), ("SST-F6", "spread_max_r"), ("SST-5W", "shrink_compare_weeks"),
]


@pytest.fixture()
def R():
    from sepa.short_term import rules
    return rules


@pytest.fixture()
def B():
    from sepa.short_term import bars
    return bars


def _all_sources(rules):
    for r in rules.RULES.values():
        for s in r["sources"]:
            yield r["id"], None, s
        for k, p in r["params"].items():
            if p["source"]:
                yield r["id"], k, p["source"]


# ════════════════════════════════════════════ rules: shape ════════════════════════════════════════════════════
def test_rule_ids_are_the_spec_list_plus_two_shared_reads(R):
    assert set(R.RULES) == SPEC_IDS | SHARED_IDS
    assert list(R.SECTION_ORDER[:2]) == ["SST-5W", "SST-MO"], "tight contraction is first on the page"


def test_every_rule_has_the_schema(R):
    keys = {"id", "version", "date", "section", "title", "text", "status", "sources", "params", "entry",
            "invalidation", "notes", "applies_to"}
    for rid, r in R.RULES.items():
        assert set(r) == keys, rid
        assert r["status"] in R.STATUSES, rid
        assert re.fullmatch(r"\d+\.\d+\.\d+", r["version"]), rid
        assert r["text"] and r["title"], rid
        for k, p in r["params"].items():
            assert set(p) == {"value", "unit", "label", "source", "note"}, (rid, k)
            assert p["label"] in R.LABELS, (rid, k)
    for _rid, _k, s in _all_sources(R):
        assert s["kind"] in R.SOURCE_KINDS


def test_param_reads_and_refuses_unknown(R):
    assert R.param("SST-F3", "rs_min") == 70
    with pytest.raises(KeyError):
        R.param("SST-F3", "rs_minimum")
    with pytest.raises(KeyError):
        R.param("SST-NOPE", "rs_min")
    with pytest.raises(KeyError):
        R.param_meta("SST-PP", "nope")


def test_ref_is_id_at_version(R):
    assert R.ref("SST-PP") == f"SST-PP@{R.RULES['SST-PP']['version']}"


def test_public_is_a_deep_copy_and_json(R):
    pub = R.public()
    json.dumps(pub, allow_nan=False)
    before = R.sha()
    pub["rules"][0]["params"]["weeks"]["value"] = 99
    pub["rules"][0]["text"] = "changed"
    assert R.sha() == before and R.param("SST-5W", "weeks") == 5
    assert pub["rules_sha"] == before
    assert [r["id"] for r in pub["rules"]][:len(R.SECTION_ORDER)] == list(R.SECTION_ORDER)


def test_sha_moves_with_any_number_and_comes_back(R):
    before = R.sha()
    assert R.sha() == before
    with R.patched("SST-MO", "contraction_max_mult", 0.7):
        assert R.param("SST-MO", "contraction_max_mult") == 0.7
        assert R.sha() != before
    assert R.param("SST-MO", "contraction_max_mult") == 0.6 and R.sha() == before


def test_patched_restores_even_on_error(R):
    with pytest.raises(RuntimeError):
        with R.patched("SST-F2", "ext_max_r", 9.0):
            raise RuntimeError("boom")
    assert R.param("SST-F2", "ext_max_r") == 0.33


def test_legal_states_pools_never_trade(R):
    for rid in ("SST-S1M", "SST-S5M", "SST-S5W", "SST-BT"):
        assert R.LEGAL_STATES[rid] == ("pool",)
        for s in ("buy_ready", "ready", "watch", "forming"):
            assert not R.is_legal(rid, s), (rid, s)
        assert R.is_legal(rid, "pool")
    for rid in ("SST-5W", "SST-MO", "SST-PP", "SST-CH-LOW", "SST-CH-MID", "SST-CH-HANDLE"):
        assert R.LEGAL_STATES[rid] == ("buy_ready", "ready", "watch", "forming")
        assert not R.is_legal(rid, "pool")
    for rid in R.LEGAL_STATES:
        assert R.is_legal(rid, "none") and R.is_legal(rid, "unreadable")
    assert not R.is_legal("SST-F1", "ready"), "a filter is not a section"
    assert not R.is_legal("SST-PP", "buyable")


def test_three_cheat_rules_share_one_set_of_numbers(R):
    p = [R.RULES[r]["params"] for r in ("SST-CH-LOW", "SST-CH-MID", "SST-CH-HANDLE")]
    assert p[0] == p[1] == p[2]
    assert R.param("SST-CH-MID", "zone_low_max_frac") < R.param("SST-CH-MID", "zone_mid_max_frac") < 1


def test_rs_is_relaxed_only_in_broken_trend_and_wide(R):
    applies = set(R.RULES["SST-F3"]["applies_to"])
    assert applies == set(R.SECTION_ORDER) - {"SST-BT", "SST-S5W"}


def test_no_price_or_market_cap_floor(R):
    """His $2 / $700M floors stay off: F5 has the house liquidity floor and nothing else."""
    assert set(R.RULES["SST-F5"]["params"]) == {"min_dollar_vol", "period_sessions"}
    vals = [p["value"] for r in R.RULES.values() for p in r["params"].values()]
    assert 700_000_000 not in vals and 700 not in vals


def test_35_day_and_reclaim_wording(R):
    bt = R.RULES["SST-BT"]
    assert "experimental metric, not a Minervini rule" in bt["text"]
    assert "A reclaim is not a setup. It needs a pivot and a stop." in " ".join([bt["text"]] + bt["notes"])
    assert R.param_meta("SST-BT", "ma_fast_sessions")["label"] == "UNMEASURED"


def test_never_the_b_word(R):
    blob = json.dumps(R.public()).lower()
    assert "bounce" not in blob


def test_rules_module_is_stdlib_only():
    code = ("import sys; from sepa.short_term import rules; rules.public(); "
            "bad=[m for m in ('sepa.scanner','pandas','numpy','pymongo','sepa.prices') if m in sys.modules]; "
            "print(','.join(bad))")
    out = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, capture_output=True, text=True,
                         env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    assert out.returncode == 0, out.stderr[-500:]
    assert out.stdout.strip() == ""


def test_bars_never_loads_the_live_scanner():
    code = ("import sys; from tests import _sst_fixtures as FX; from sepa.short_term import bars; "
            "c=bars.closed(FX.meta('BRZE')); bars.weeks(c); bars.months(c); "
            "print('sepa.scanner' in sys.modules)")
    out = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, capture_output=True, text=True,
                         env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    assert out.returncode == 0, out.stderr[-500:]
    assert out.stdout.strip().splitlines()[-1] == "False"


# ════════════════════════════════════════════ §4 parity: labels and sources ════════════════════════════════════
def test_every_book_param_names_a_page_and_a_phrase(R):
    n = 0
    for rid, r in R.RULES.items():
        for k, p in r["params"].items():
            if p["label"] == "BOOK":
                s = p["source"] or {}
                assert s.get("kind") in ("tlsw", "ttlac"), (rid, k)
                assert isinstance(s.get("page"), int) and s.get("phrase") and len(s["phrase"].split()) >= 3, (rid, k)
                n += 1
    assert n >= 20


def test_every_video_param_names_a_timestamp(R):
    for rid, r in R.RULES.items():
        for k, p in r["params"].items():
            if p["label"] == "VIDEO":
                s = p["source"] or {}
                assert s.get("kind") == "video_minervini", (rid, k)
                assert s.get("url") and s.get("start") and s.get("end") and s.get("phrase"), (rid, k)


def test_every_house_param_names_its_live_source(R):
    for rid, r in R.RULES.items():
        for k, p in r["params"].items():
            if p["label"] == "HOUSE":
                s = p["source"] or {}
                assert s.get("kind") == "house" and s.get("file") and s.get("symbol"), (rid, k)
                assert (REPO / s["file"]).exists(), (rid, k, s["file"])


@pytest.mark.parametrize("rid,name", MUST_BE_UNMEASURED)
def test_research_numbers_carry_no_book_or_video_label(R, rid, name):
    assert R.param_meta(rid, name)["label"] == "UNMEASURED"


def _secs(ts: str) -> int:
    m, s = ts.split(":")
    return int(m) * 60 + int(s)


def _minervini_in_presenter_span(src) -> bool:
    return (src.get("kind") == "video_minervini" and V21_ID in (src.get("url") or "")
            and _secs(src["start"]) <= _secs("3:57") and _secs(src["end"]) >= _secs("1:01"))


def test_no_minervini_label_inside_the_presenter_span(R):
    hits = [(rid, k) for rid, k, s in _all_sources(R) if _minervini_in_presenter_span(s)]
    assert not hits, hits


def test_presenter_span_check_catches_a_mislabel():
    assert _minervini_in_presenter_span({"kind": "video_minervini", "url": f"x?v={V21_ID}", "start": "3:22",
                                         "end": "3:37"})
    assert _minervini_in_presenter_span({"kind": "video_minervini", "url": f"x?v={V21_ID}", "start": "0:50",
                                         "end": "1:05"})
    assert not _minervini_in_presenter_span({"kind": "video_presenter", "url": f"x?v={V21_ID}", "start": "3:22",
                                             "end": "3:37"})
    assert not _minervini_in_presenter_span({"kind": "video_minervini", "url": f"x?v={V21_ID}", "start": "3:58",
                                             "end": "4:15"})


# ── the phrase must be on that page (spec §4, C23) ─────────────────────────────────────────────────────────────
def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = s.replace("—", " ").replace("–", "-")
    s = re.sub(r"-\s*\n\s*", "-", s)
    return re.sub(r"\s+", " ", s).strip().lower()


@pytest.fixture(scope="module")
def pages():
    if not BOOKS.exists():
        pytest.skip(f"{BOOKS} absent (gitignored, host-extracted): BOOK phrase parity not checked here")
    out = {}
    for line in BOOKS.read_text().splitlines():
        r = json.loads(line)
        page = r["printed_page"] if r["book"] == "tlsw" else r["pdf_page"]
        if page is not None:
            out[(r["book"], int(page))] = out.get((r["book"], int(page)), "") + "\n" + r["text"]
    return out


def _on_page(pages, kind, page, phrase) -> bool:
    return _norm(phrase) in _norm(pages.get((kind, page), ""))


def test_every_book_phrase_is_on_its_page(R, pages):
    checked, missing = 0, []
    for rid, k, s in _all_sources(R):
        if s["kind"] in ("tlsw", "ttlac"):
            checked += 1
            if not _on_page(pages, s["kind"], s["page"], s["phrase"]):
                missing.append((rid, k, s["kind"], s["page"], s["phrase"]))
    assert checked >= 30
    assert not missing, missing


def test_phrase_check_is_not_a_bare_number_match(pages):
    """Negative: the right phrase on the wrong page fails; a bare number on the right page is not enough."""
    assert _on_page(pages, "tlsw", 79, "no less than 70")
    assert not _on_page(pages, "tlsw", 80, "no less than 70")
    assert not _on_page(pages, "tlsw", 255, "no less than 70")
    assert not _on_page(pages, "ttlac", 140, "100 percent or more in less than eight weeks")


# ── HOUSE numbers equal their live source ──────────────────────────────────────────────────────────────────────
def _ts_const(name: str):
    src = (REPO / "frontend" / "src" / "lib" / "pivotTiming.ts").read_text()
    m = re.search(rf"export const {name}\s*=\s*([\d.]+)\s*;", src)
    return None if m is None else float(m.group(1))


def _src(rel: str) -> str:
    return (BACKEND / rel).read_text()


def test_house_chase_ceiling_equals_the_live_gate(R):
    from sepa import scanner
    assert R.param("SST-F2", "buy_max_ext_pct") == scanner.BUYABLE_MAX_EXT_PCT
    assert R.param("SST-F2", "buy_max_ext_pct") == _ts_const("BUY_ZONE_PCT")


def test_house_pivot_timing_equals_the_frontend(R):
    assert R.param("SST-STATE", "ready_window_pct") == _ts_const("NEAR_PIVOT_PCT")
    assert R.param("SST-STATE", "recent_breakout_max_sessions") == _ts_const("RECENT_BREAKOUT_MAX_DAYS")
    assert R.param("SST-STATE", "breakout_vol_mult") == _ts_const("BREAKOUT_VOL_MULT")


def test_ts_parser_refuses_a_renamed_constant():
    assert _ts_const("NEAR_PIVOT_PCT_RENAMED") is None


def test_house_breakout_volume_equals_volume_py(R):
    src = _src("sepa/volume.py")
    mult = re.search(r"v > ([\d.]+) \* vol_avg50", src)
    avg = re.search(r"vol_avg50 = v\.rolling\((\d+)\)\.mean\(\)", src)
    assert mult and avg
    assert R.param("SST-STATE", "breakout_vol_mult") == float(mult.group(1))
    assert R.param("SST-STATE", "breakout_vol_avg_sessions") == int(avg.group(1))
    assert R.param("SST-PP", "run_vol_prior_sessions") == int(avg.group(1))


def test_house_liquidity_equals_adr(R):
    from sepa import adr
    sig = inspect.signature(adr.liquidity_check).parameters
    assert R.param("SST-F5", "min_dollar_vol") == sig["min_dollar_vol"].default
    assert R.param("SST-F5", "period_sessions") == sig["period"].default


def test_house_earnings_window_equals_entry_exit(R):
    from sepa import entry_exit
    assert R.param("SST-STATE", "earnings_block_days") == entry_exit.PREEARNINGS_BLOCK_DAYS


def test_house_moving_averages_equal_trend_template(R):
    src = _src("sepa/trend_template.py")
    for name in ("ma_short_sessions", "ma_mid_sessions", "ma_long_sessions"):
        assert f"close.rolling({R.param('SST-STATE', name)}).mean()" in src, name
    assert f"ma200.iloc[-{R.param('SST-STATE', 'ma200_rise_sessions') + 1}]" in src
    assert f"ma200.iloc[-{R.param('SST-F4', 'ma200_fall_sessions') + 1}]" in src
    assert f"ma200.iloc[-{R.param('SST-STATE', 'ma200_5mo_sessions') + 1}]" in src
    assert f"len(df) < {R.param('SST-STATE', 'template_min_bars')}" in src
    assert R.param("SST-STATE", "five_month_min_bars") == (R.param("SST-STATE", "ma_long_sessions")
                                                           + R.param("SST-STATE", "ma200_5mo_sessions"))


def test_house_split_cliff_equals_the_cache_guard(R):
    from sepa import prices
    assert R.param("SST-STATE", "split_cliff_ratio") == prices._SCALE_GLITCH_RATIO
    up, dn = R.param("SST-STATE", "split_flag_up_ratio"), R.param("SST-STATE", "split_flag_down_ratio")
    assert 1 < up < prices._SCALE_GLITCH_RATIO and 1 / prices._SCALE_GLITCH_RATIO < dn < 1


def test_house_broken_trend_numbers(R):
    from chart_maps import golden_cross_tab
    from sepa import prices, stage_turn
    assert R.param("SST-BT", "min_bars") == stage_turn.STAGE_MIN_BARS
    assert R.param("SST-BT", "px_dp") == golden_cross_tab.PX_DP
    assert R.param("SST-BT", "reclaim_window_open") == golden_cross_tab.CROSS_WINDOW_SESSIONS
    doc = prices._stored_day.__doc__
    hours = R.param("SST-BT", "full_fetch_stamp_hours")
    assert "02:00 / 04:00 / 05:00" in doc and hours == (2, 4, 5)
    assert R.param("SST-BT", "reclaim_window_open") in R.param("SST-BT", "reclaim_window_chips")
    assert R.param("SST-BT", "origin_window_open") in R.param("SST-BT", "origin_window_chips")


def test_house_regime_line_equals_market_regime(R):
    from sepa import market_regime as MR
    d, s = R.param("SST-REGIME", "correction_dist_days"), R.param("SST-REGIME", "correction_score_below")
    assert MR._label_from_score(70, d, 7)[0] == "market_in_correction"
    assert MR._label_from_score(70, d - 1, 7)[0] != "market_in_correction"
    assert MR._label_from_score(s - 0.01, 0, 7)[0] == "market_in_correction"
    assert MR._label_from_score(s, 0, 7)[0] != "market_in_correction"
    assert MR._CACHE_TTL_SEC == R.param("SST-REGIME", "cache_minutes") * 60


def test_house_vcp_numbers(R):
    from sepa import vcp
    assert inspect.signature(vcp._find_swings).parameters["window"].default == R.param("SST-CONTRACTION",
                                                                                     "swing_sessions")
    assert f"depths[-1] <= depths[0] * {R.param('SST-MO', 'contraction_max_mult')}" in _src("sepa/vcp.py")


def test_borrowed_ten_percent_is_the_power_play_tight_rule(R):
    assert R.param("SST-5W", "total_range_max_pct") == R.param("SST-PP", "tight_max_pct")
    assert R.param_meta("SST-5W", "total_range_max_pct")["label"] == "UNMEASURED"
    assert R.param_meta("SST-PP", "tight_max_pct")["label"] == "BOOK"


# ── no numeric literal in a detector (spec §4) ─────────────────────────────────────────────────────────────────
ALLOWED_LITERALS = {0, 1, 100}


def _literals(src: str) -> list:
    out = []
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            if node.value not in ALLOWED_LITERALS:
                out.append((node.lineno, node.value))
    return out


def test_detectors_hold_no_rule_number():
    present = [p for p in DETECTOR_FILES if p.exists()]
    if not present:
        pytest.skip("no detector landed yet (WP-2 / WP-3)")
    bad = {str(p.relative_to(BACKEND)): _literals(p.read_text()) for p in present}
    bad = {k: v for k, v in bad.items() if v}
    assert not bad, f"numeric literals other than 0, 1, 100 — take them from rules.param: {bad}"


def test_literal_scan_catches_and_allows():
    assert _literals("x = a > 0.6\ny = b[-5]\n") == [(1, 0.6), (2, 5)]
    assert _literals('"""says 10% in words"""\nz = c[-1] * 100 + 0\nok = True\n') == []


# ════════════════════════════════════════════ the generated doc ═══════════════════════════════════════════════
def _doc_module():
    spec = importlib.util.spec_from_file_location("sst_rules_doc", DOC_SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_doc_is_fresh(R):
    assert DOC.read_text() == _doc_module().render(), "stale: run scripts/sst_rules_doc.py"


def test_doc_carries_the_sha_ids_and_versions(R):
    text = DOC.read_text()
    assert R.sha() in text
    for rid in R.RULES:
        assert R.ref(rid) in text, rid


def test_doc_goes_stale_when_a_number_moves(R):
    with R.patched("SST-5W", "total_range_max_pct", 12):
        assert DOC.read_text() != _doc_module().render()


def test_doc_check_mode_exit_codes(tmp_path):
    mod = _doc_module()
    assert mod.main(["--check"]) == 0
    mod.DOC = tmp_path / "missing.md"
    assert mod.main(["--check"]) == 1


# ════════════════════════════════════════════ bars: one read ══════════════════════════════════════════════════
class _FakeColl:
    """price_cache stand-in: `find` only. Every write method raises."""

    def __init__(self, docs, raise_on_find=False):
        self.docs, self.raise_on_find, self.finds = docs, raise_on_find, []

    def find(self, q, proj=None):
        self.finds.append((q, proj))
        if self.raise_on_find:
            raise RuntimeError("down")
        want = set(q["symbol"]["$in"])
        return [d for d in self.docs if d["symbol"] in want]

    def find_one(self, q, *a, **k):
        return next((d for d in self.docs if d["symbol"] == q["symbol"]), None)

    def __getattr__(self, name):
        if name.startswith(("insert", "update", "replace", "delete", "create_index", "bulk", "drop")):
            raise AssertionError(f"write attempted: {name}")
        raise AttributeError(name)


def test_frame_from_doc_equals_the_apps_reshaping(B):
    for s in FX.names():
        m = B.frame_from_doc(FX.doc(s))
        assert m["frame"].equals(FX.frame(s)), s
        assert m["cached_at"] == float(FX.doc(s)["cached_at"])


def test_frame_from_doc_equals_cached_frame_meta(B, monkeypatch):
    from sepa import prices
    docs = [FX.doc(s) for s in ("BRZE", "CALY", "SPY")]
    monkeypatch.setattr(prices, "_get_mongo", lambda: _FakeColl(docs))
    for d in docs:
        live = prices.cached_frame_meta(d["symbol"])
        mine = B.frame_from_doc(d)
        assert live["frame"].equals(mine["frame"]) and live["cached_at"] == mine["cached_at"]


def test_load_is_one_find_and_never_writes(B):
    docs = [FX.doc(s) for s in ("BRZE", "CALY", "SPY")]
    coll = _FakeColl(docs)
    out = B.load(["brze", "CALY", "CALY", " spy ", "NOPE", ""], coll=coll)
    assert len(coll.finds) == 1
    q, proj = coll.finds[0]
    assert q == {"symbol": {"$in": ["BRZE", "CALY", "SPY", "NOPE"]}}
    assert proj == {"_id": 0, "symbol": 1, "cached_at": 1, "bars": 1}
    assert sorted(out) == ["BRZE", "CALY", "SPY"] and "NOPE" not in out
    assert out["BRZE"]["frame"].equals(FX.frame("BRZE"))


def test_load_empty_list_reads_nothing(B):
    coll = _FakeColl([])
    assert B.load([], coll=coll) == {} and coll.finds == []


def test_load_store_down_is_an_error_not_zero_names(B, monkeypatch):
    from sepa import prices
    with pytest.raises(B.BarsUnavailable):
        B.load(["BRZE"], coll=_FakeColl([], raise_on_find=True))
    monkeypatch.setattr(prices, "_get_mongo", lambda: None)
    with pytest.raises(B.BarsUnavailable):
        B.load(["BRZE"])


def test_load_skips_a_bad_doc_and_keeps_the_rest(B):
    bad = {"symbol": "BAD", "cached_at": 1.0, "bars": [{"date": "x"}]}
    out = B.load(["BAD", "SPY"], coll=_FakeColl([bad, FX.doc("SPY")]))
    assert list(out) == ["SPY"]


def test_bad_cached_at_is_served_as_marked_bad(B):
    from mcp_rs import bars_ro
    for ca in (None, "x", True, float("nan"), 0):
        d = dict(FX.doc("SPY"), cached_at=ca)
        m = B.frame_from_doc(d)
        c = B.closed(m)
        assert c["closed"] is None and c["reason"] == bars_ro.BAD_HISTORY_REASON, ca


# ════════════════════════════════════════════ bars: closed and as-of ══════════════════════════════════════════
def test_frozen_bars_are_closed_after_the_half_day_close(B):
    from mcp_rs import bars_ro
    c = B.closed(FX.meta("BRZE"))
    assert c["closed_basis"] == bars_ro.BASIS_AFTER_CLOSE and c["partial"] is None
    assert c["as_of"] == FX.AS_OF and len(c["closed"]) == len(FX.frame("BRZE"))


def test_half_day_bar_cached_before_close_plus_settle_is_partial(B):
    from mcp_rs import bars_ro
    settle = bars_ro.settle_sec()
    base = FX.epoch_et(FX.AS_OF, 13, 0)
    df = FX.frame("BRZE")
    for ca, partial in ((FX.epoch_et(FX.AS_OF, 12, 59), True), (base + settle - 1, True), (base + settle, False)):
        c = B.closed({"frame": df, "cached_at": ca})
        assert (c["partial"] is not None) is partial, ca
        if partial:
            assert c["partial"]["date"] == "2026-12-24" and c["as_of"] == date(2026, 12, 23)
            assert c["closed_basis"] == bars_ro.BASIS_NOT_PROVABLE
        else:
            assert c["as_of"] == FX.AS_OF


def test_full_day_uses_four_pm(B):
    from mcp_rs import bars_ro
    df = FX.frame("BRZE")
    df = df[[ts.date() <= date(2026, 12, 23) for ts in df.index]]
    early = B.closed({"frame": df, "cached_at": FX.epoch_et(date(2026, 12, 23), 15, 59)})
    late = B.closed({"frame": df, "cached_at": FX.epoch_et(date(2026, 12, 23), 16, 0) + bars_ro.settle_sec()})
    assert early["partial"] is not None and late["partial"] is None


def test_as_of_cuts_later_bars_first(B):
    m = FX.meta("CALY")
    c = B.closed(m, as_of=date(2026, 12, 18))
    assert c["as_of"] == date(2026, 12, 18) and c["closed_basis"] == B.BASIS_AS_OF
    assert max(ts.date() for ts in c["closed"].index) == date(2026, 12, 18)
    assert c["partial"] is None


def test_as_of_after_the_last_bar_falls_back_to_the_rule(B):
    from mcp_rs import bars_ro
    c = B.closed(FX.meta("CALY"), as_of=date(2027, 1, 5))
    assert c["closed_basis"] == bars_ro.BASIS_AFTER_CLOSE and c["as_of"] == FX.AS_OF


def test_as_of_before_history_is_empty_not_an_error(B):
    from mcp_rs import bars_ro
    c = B.closed(FX.meta("CALY"), as_of=date(2020, 1, 2))
    assert c["as_of"] is None and len(c["closed"]) == 0 and c["reason"] == bars_ro.NO_CLOSED_REASON
    assert B.weeks(c) == [] and B.months(c) == []


def test_no_history(B):
    from mcp_rs import bars_ro
    for m in (None, {}, {"frame": None, "cached_at": 1.0}):
        c = B.closed(m)
        assert c["closed"] is None and c["reason"] == bars_ro.NO_HISTORY_REASON
        assert B.weeks(c) == []


@pytest.mark.parametrize("cut", [date(2026, 10, 30), date(2026, 11, 25), date(2026, 12, 9), date(2026, 12, 18)])
def test_no_look_ahead_adding_later_bars_changes_nothing(B, cut):
    """The as-of answer on the full frame equals the answer on a frame that ends at the cut."""
    full = FX.meta("VRDN")
    df = full["frame"]
    short = {"frame": df[[ts.date() <= cut for ts in df.index]], "cached_at": FX.epoch_et(cut, 20, 0)}
    for fn in (B.weeks, B.months):
        a = fn(B.closed(full, as_of=cut))
        b = fn(B.closed(short))
        assert a == b, (fn.__name__, cut)
        assert fn(B.closed(full), as_of=cut) == b
        assert all(date.fromisoformat(r["start"]) <= cut for r in a)


# ════════════════════════════════════════════ bars: weeks and months ══════════════════════════════════════════
def _row(rows, start):
    return next(r for r in rows if r["start"] == start)


def _vol(df, days):
    v = [float(df["volume"].iloc[i]) for i, ts in enumerate(df.index) if ts.date() in days]
    return sum(v) / len(v)


def test_christmas_week_is_complete_at_four_of_four_without_the_half_day_volume(B):
    df = FX.frame("BRZE")
    w = _row(B.weeks(B.closed(FX.meta("BRZE"))), "2026-12-21")
    assert w["kind"] == "complete" and w["sessions_n"] == 4 and w["market_days_n"] == 4 and w["half_days_n"] == 1
    assert w["end"] == "2026-12-24"
    full = {date(2026, 12, 21), date(2026, 12, 22), date(2026, 12, 23)}
    assert w["vol_per_full_session"] == pytest.approx(_vol(df, full))
    assert w["vol_per_full_session"] != pytest.approx(_vol(df, full | {date(2026, 12, 24)}))


def test_thanksgiving_week_is_complete_at_four_of_four(B):
    w = _row(B.weeks(B.closed(FX.meta("CALY"))), "2026-11-23")
    assert (w["kind"], w["sessions_n"], w["market_days_n"], w["half_days_n"]) == ("complete", 4, 4, 1)
    df = FX.frame("CALY")
    assert w["vol_per_full_session"] == pytest.approx(
        _vol(df, {date(2026, 11, 23), date(2026, 11, 24), date(2026, 11, 25)}))


def test_good_friday_week_completes_on_thursday(B):
    days = FX.market_days(date(2026, 1, 5), date(2026, 4, 2))
    df = FX.synth(days)
    w = _row(B.weeks({"closed": df, "partial": None}), "2026-03-30")
    assert (w["kind"], w["sessions_n"], w["market_days_n"], w["end"]) == ("complete", 4, 4, "2026-04-02")
    w2 = _row(B.weeks(df[:-1]), "2026-03-30")
    assert w2["kind"] == "developing", "Wednesday close: Thursday still to come"


def test_developing_week_and_month_enter_no_measure(B):
    """A partial 12-24 bar makes the week and the month developing; changing that bar changes no complete row."""
    m = FX.meta("CALY")
    early = {"frame": m["frame"], "cached_at": FX.epoch_et(FX.AS_OF, 12, 59)}
    w, mo = B.weeks(B.closed(early)), B.months(B.closed(early))
    assert w[-1]["start"] == "2026-12-21" and w[-1]["kind"] == "developing"
    assert mo[-1]["start"] == "2026-12-01" and mo[-1]["kind"] == "developing"
    df2 = m["frame"].copy()
    df2.iloc[-1, df2.columns.get_loc("high")] *= 3
    df2.iloc[-1, df2.columns.get_loc("volume")] *= 50
    w2 = B.weeks(B.closed({"frame": df2, "cached_at": early["cached_at"]}))
    assert B.completed(w) == B.completed(w2)
    assert all(r["kind"] != "complete" for r in w if r["start"] == "2026-12-21")


def test_week_with_sessions_still_to_come_is_developing(B):
    df = FX.frame("CALY")
    df = df[[ts.date() <= date(2026, 12, 22) for ts in df.index]]
    w = B.weeks(B.closed({"frame": df, "cached_at": FX.epoch_et(date(2026, 12, 22), 20, 0)}))
    assert w[-1]["start"] == "2026-12-21" and w[-1]["kind"] == "developing"
    assert w[-1]["sessions_n"] == 2 and w[-1]["market_days_n"] == 4


def test_december_month_is_developing_on_christmas_eve_and_november_complete(B):
    mo = B.months(B.closed(FX.meta("CALY")))
    assert _row(mo, "2026-12-01")["kind"] == "developing"
    nov = _row(mo, "2026-11-01")
    assert (nov["kind"], nov["sessions_n"], nov["market_days_n"], nov["half_days_n"]) == ("complete", 20, 20, 1)


def test_gap_eight_months_ago_changes_only_its_own_periods(B):
    m = FX.meta("CALY")
    df = m["frame"]
    drop = date(2026, 4, 15)
    gapped = {"frame": df[[ts.date() != drop for ts in df.index]], "cached_at": m["cached_at"]}
    a, b = B.weeks(B.closed(m)), B.weeks(B.closed(gapped))
    assert len(a) == len(b)
    diff = [(x["start"], y["kind"]) for x, y in zip(a, b) if x != y]
    assert diff == [("2026-04-13", "data_gap")]
    assert a[-5:] == b[-5:]
    ma, mb = B.months(B.closed(m)), B.months(B.closed(gapped))
    assert [(x["start"], y["kind"]) for x, y in zip(ma, mb) if x != y] == [("2026-04-01", "data_gap")]


def test_gap_inside_the_last_five_weeks_is_a_data_gap(B):
    m = FX.meta("CALY")
    df = m["frame"]
    w = B.weeks(B.closed({"frame": df[[ts.date() != date(2026, 12, 9) for ts in df.index]],
                          "cached_at": m["cached_at"]}))
    row = _row(w, "2026-12-07")
    assert row["kind"] == "data_gap" and "2026-12-09" in row["reason"]
    assert len(B.completed(w[-5:])) == 4


def test_a_real_missing_session_on_file_reads_data_gap(B):
    """REPL's stored history has no 2026-07-30 bar: that week is a gap, the weeks around it are not."""
    w = B.weeks(B.closed(FX.meta("REPL")))
    assert _row(w, "2026-07-27")["kind"] == "data_gap"
    assert _row(w, "2026-07-20")["kind"] == "complete" and _row(w, "2026-08-03")["kind"] == "complete"


def test_a_bar_on_a_closed_day_is_a_gap_not_a_session(B):
    days = FX.market_days(date(2026, 11, 2), date(2026, 11, 27)) + [date(2026, 11, 26)]
    df = FX.synth(sorted(days))
    w = _row(B.weeks(df), "2026-11-23")
    assert w["kind"] == "data_gap" and "closed" in w["reason"]


def test_history_starting_mid_week_is_not_complete(B):
    days = FX.market_days(date(2026, 3, 4), date(2026, 3, 27))
    w = B.weeks(FX.synth(days))
    assert w[0]["kind"] == "data_gap" and w[0]["reason"] == "history starts inside this period"
    assert all(r["kind"] == "complete" for r in w[1:])


def test_weeks_before_the_holiday_table_are_calendar_unknown(B):
    w = B.weeks(B.closed(FX.meta("BRZE")))
    assert [r["kind"] for r in w[:2]] == ["calendar_unknown", "calendar_unknown"]
    assert _row(w, "2025-01-06")["kind"] == "complete" and _row(w, "2025-01-06")["market_days_n"] == 4
    assert min(B.calendar_years()) == 2025
    ys = B.calendar_years()
    assert list(ys) == list(range(ys[0], ys[-1] + 1))


def test_sessions_override_reads_old_weeks_from_spy_bars(B):
    """A study takes sessions from SPY's own bars before 2025 (spec §6)."""
    spy = [ts.date() for ts in FX.frame("SPY").index]
    w = B.weeks(B.closed(FX.meta("BRZE")), sessions=spy)
    row = _row(w, "2024-12-30")
    assert row["kind"] == "complete" and row["market_days_n"] == 4
    assert _row(w, "2024-12-23")["kind"] == "calendar_unknown", "SPY's history starts 12-24: Monday unknown"


def test_zero_volume_full_session_makes_volume_unknown(B):
    days = FX.market_days(date(2026, 6, 1), date(2026, 6, 26))
    df = FX.synth(days)
    df.iloc[7, df.columns.get_loc("volume")] = 0.0
    w = B.weeks(df)
    assert _row(w, "2026-06-08")["vol_per_full_session"] is None
    assert _row(w, "2026-06-08")["kind"] == "complete", "unknown volume is not a gap and not a fail"
    assert _row(w, "2026-06-01")["vol_per_full_session"] == pytest.approx(1_000_000.0)


def test_week_with_no_full_session_has_unknown_volume(B):
    days = FX.market_days(date(2026, 6, 1), date(2026, 6, 12))
    df = FX.synth(days)
    halves = [d for d in days if d >= date(2026, 6, 8)]
    w = B.weeks(df, half_days=halves)
    assert _row(w, "2026-06-08")["vol_per_full_session"] is None
    assert _row(w, "2026-06-08")["half_days_n"] == 5


def test_period_rows_have_the_frozen_interface_fields(B):
    keys = {"end", "o", "h", "l", "c", "vol_per_full_session", "sessions_n", "market_days_n", "half_days_n", "kind"}
    for fn in (B.weeks, B.months):
        for r in fn(B.closed(FX.meta("SPY"))):
            assert keys <= set(r) and r["kind"] in B.KINDS


def test_stored_day_matches_bars_ro_on_every_stamp(B):
    from mcp_rs import bars_ro
    hours = set()
    for s in FX.names():
        df = FX.frame(s)
        assert B._days(df) == [bars_ro.stored_day(ts) for ts in df.index], s
        hours |= {ts.hour for ts in df.index}
    assert {0, 5} <= hours


def test_market_days_helper(B):
    assert B.market_days(date(2026, 12, 21), date(2026, 12, 25)) == [date(2026, 12, d) for d in (21, 22, 23, 24)]
    assert B.market_days(date(2024, 12, 30), date(2025, 1, 3)) is None


def test_every_fixture_name_bins_cleanly(B):
    """Sanity over the frozen set: from 2025 on every week is complete except REPL's real gap and the developing
    month; nothing after the as-of day appears."""
    for s in FX.names():
        c = B.closed(FX.meta(s))
        for r in B.weeks(c):
            assert date.fromisoformat(r["start"]) <= FX.AS_OF
            if r["start"] >= "2025-01-06" and not (s == "REPL" and r["start"] == "2026-07-27"):
                assert r["kind"] == "complete", (s, r["start"], r["reason"])
