"""volbase WP-R — the runner (scripts/aplus_volume_floor_3bases_study.py). Mongo-free, no network, no container."""
from __future__ import annotations

import gzip
import json
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from catalysts.medical.reaction import next_market_day, prev_market_day
from chart_maps.gajjala_watch import constants as WC
from daytrading import data as DT
from scripts import aplus_volume_floor_3bases_study as R
from scripts import resiliency_study as RS

BACKEND = Path(R.__file__).resolve().parents[1]


def _args(out, stage="features", **kw):
    a = dict(stage=stage, name=None, out=str(out), stride=1, offset=0, workers=1, design=None, prereg=None)
    a.update(kw)
    return SimpleNamespace(**a)


# ── module shape ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_module_top_is_stdlib_only():
    code = ("import sys; from scripts import aplus_volume_floor_3bases_study; "
            "print(sorted(m for m in sys.modules if m.split('.')[0] in "
            "('chart_maps','daytrading','pymongo','pandas','numpy','scripts.volbase_stats')))")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=str(BACKEND))
    assert r.stdout.strip().splitlines()[-1] == "[]"


def test_owner_number_imported_not_typed():
    src = Path(R.__file__).read_text()
    assert "WC.RUNNERS_SEAT_APLUS_PCT" in src
    E = SimpleNamespace(WC=WC)
    assert E.WC.RUNNERS_SEAT_APLUS_PCT == WC.RUNNERS_SEAT_APLUS_PCT
    assert "bounce" not in src.lower()


def test_typed_constants():
    t = R.typed()
    assert t["SEED"] == 20261208 and t["FIRST_SESSION"] == "2026-10-13" and t["OOS_FROM"] == "2026-11-11"
    assert t["FETCH_MAX_SESSIONS"] == 40 and t["QUANTILES"] == 5 and t["M"] == 1


# ── argument and clock refusals ──────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("stage", ["features", "results", "freeze"])
def test_NEGATIVE_workers_outside_data_is_exit_3(stage, tmp_path):
    assert R.main([stage, "--out", str(tmp_path), "--workers", "4"]) == R.EXIT_INPUT


@pytest.mark.parametrize("stage", ["freeze", "results"])
def test_NEGATIVE_stride_on_freeze_or_results_is_exit_3(stage, tmp_path):
    assert R.main([stage, "--out", str(tmp_path), "--stride", "10"]) == R.EXIT_INPUT


def test_NEGATIVE_no_out_is_exit_3():
    assert R.main(["features"]) == R.EXIT_INPUT


@pytest.mark.parametrize("stage", ["data", "features", "results"])
def test_NEGATIVE_inside_rth_window_refused_exit_2(stage, tmp_path, monkeypatch):
    noon = datetime(2026, 12, 8, 17, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(R, "_NOW", {"fn": lambda: noon})
    assert RS.refused_window(R.now_et())
    fn = {"data": R.stage_data, "features": R.stage_features, "results": R.stage_results}[stage]
    assert fn(_args(tmp_path, stage=stage)) == R.EXIT_CLOCK
    assert not (tmp_path / "cohort.json").exists()


def test_stride_never_first_n():
    syms = [f"S{i:03d}" for i in range(100)]
    got = R._stride(syms, 10, 3)
    assert len(got) == 10 and got[0] == "S003" and got != sorted(syms)[:10]
    assert R._stride(syms, 1, 0) == sorted(syms)


# ── fetch ranges ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_ranges_never_span_more_than_40_sessions():
    cal = [f"d{i:03d}" for i in range(120)]
    need = set(cal[::3])
    rs = R._ranges(cal, need)
    pos = {d: i for i, d in enumerate(cal)}
    assert all(pos[b] - pos[a] < R.FETCH_MAX_SESSIONS for a, b in rs)
    covered = {d for a, b in rs for d in cal[pos[a]:pos[b] + 1]}
    assert need <= covered


# ── fetch: one breaker per worker, failures never cached, no exception text ──────────────────────────────────────
def _E():
    return SimpleNamespace(DT=DT, prev_day=prev_market_day, next_day=next_market_day)


def _df():
    idx = pd.to_datetime(["2026-12-01 15:00"])
    return pd.DataFrame({"open": [1.0], "high": [1.0], "low": [1.0], "close": [1.0], "volume": [10.0],
                         "vwap_bar": [1.0]}, index=idx)


def test_fetch_caches_success_and_never_caches_failure(tmp_path, capsys):
    calls, breakers = [], set()

    def fetch(sym, a, b, cb=None, adjusted=False):
        calls.append(sym)
        breakers.add(id(cb))
        if sym == "BAD":
            raise RuntimeError("https://api.example/x?apiKey=SECRETKEY")
        return _df()

    plan = {"GOOD": {"u": [("2026-12-01", "2026-12-01")], "a": [("2026-11-02", "2026-12-01")]},
            "BAD": {"u": [("2026-12-01", "2026-12-01")], "a": []}}
    st = R.fetch_all(_E(), tmp_path, plan, workers=2, fetch=fetch, splits_fetch=lambda s, since: [])
    assert (tmp_path / "cache" / "u" / "GOOD" / "2026-12-01_2026-12-01.json.gz").exists()
    assert not (tmp_path / "cache" / "u" / "BAD").exists()
    assert st["failed_ranges"] == [["BAD", "u", "2026-12-01", "2026-12-01"]]
    assert st["provider_failures"] == DT._CB_TRIP_AFTER and calls.count("BAD") == DT._CB_TRIP_AFTER
    assert len(breakers) == 2
    out = capsys.readouterr().out
    assert "SECRETKEY" not in out and "RuntimeError" in out
    st2 = R.fetch_all(_E(), tmp_path, plan, workers=1, fetch=fetch, splits_fetch=lambda s, since: [])
    assert st2["cached"] == 2


def test_NEGATIVE_consecutive_exhausted_ranges_stop_the_run(tmp_path):
    def fetch(sym, a, b, cb=None, adjusted=False):
        raise OSError("down")
    plan = {f"S{i}": {"u": [("2026-12-01", "2026-12-01")], "a": []} for i in range(6)}
    st = R.fetch_all(_E(), tmp_path, plan, workers=1, fetch=fetch, splits_fetch=lambda s, since: [])
    assert st["stopped_early"] is True and len(st["failed_ranges"]) == DT._CB_TRIP_AFTER


def test_cache_roundtrip():
    doc = R._df_to_doc(_df())
    back = R._doc_to_df(json.loads(json.dumps(doc)))
    assert float(back["volume"].iloc[0]) == 10.0 and "session" in back.columns


# ── freeze ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _ready(out, stride=1):
    out.mkdir(parents=True, exist_ok=True)
    for n in ("cohort.json", "features.json"):
        (out / n).write_text("{}")
    (out / "features.done").write_text(json.dumps({"ok": True, "stride": stride, "scripts": R._scripts_sha()}))
    d, p = out.parent / "design.md", out.parent / "prereg.md"
    d.write_text("design")
    p.write_text("prereg")
    return _args(out, stage="freeze", design=str(d), prereg=str(p))


def test_freeze_writes_seven_lines_and_check_passes(tmp_path):
    out = tmp_path / "out"
    a = _ready(out)
    assert R.stage_freeze(a) == R.EXIT_OK
    lines = (out / "freeze.sha256").read_text().strip().splitlines()
    assert len(lines) == 7
    assert R.check_freeze(out) == R._sha256_file(out / "freeze.sha256")


def test_NEGATIVE_freeze_refuses_second_time_and_after_outcomes(tmp_path):
    out = tmp_path / "out"
    a = _ready(out)
    assert R.stage_freeze(a) == R.EXIT_OK
    assert R.stage_freeze(a) == R.EXIT_INPUT
    out2 = tmp_path / "o2"
    a2 = _ready(out2)
    (out2 / "outcomes.json").write_text("{}")
    assert R.stage_freeze(a2) == R.EXIT_INPUT
    assert not (out2 / "freeze.sha256").exists()


def test_NEGATIVE_freeze_refuses_strided_features(tmp_path):
    out = tmp_path / "out"
    assert R.stage_freeze(_ready(out, stride=10)) == R.EXIT_INPUT
    assert not (out / "freeze.sha256").exists()


def test_NEGATIVE_freeze_refuses_missing_inputs(tmp_path):
    out = tmp_path / "out"
    a = _ready(out)
    (out / "features.done").unlink()
    assert R.stage_freeze(a) == R.EXIT_INPUT
    out2 = tmp_path / "o2"
    a2 = _ready(out2)
    a2.prereg = None
    assert R.stage_freeze(a2) == R.EXIT_INPUT


def test_features_done_records_every_hashed_script():
    sha = R._scripts_sha()
    assert sorted(sha) == sorted(R.HASHED_SCRIPTS)
    assert all(sha[n] == R._sha256_file(R.WORK_ROOT / n) for n in R.HASHED_SCRIPTS)
    import inspect
    assert '"scripts": _scripts_sha()' in inspect.getsource(R.stage_features)


def _work_copy(tmp_path, monkeypatch):
    w = tmp_path / "work"
    for n in R.HASHED_SCRIPTS:
        (w / n).parent.mkdir(parents=True, exist_ok=True)
        (w / n).write_bytes((BACKEND / n).read_bytes())
    monkeypatch.setattr(R, "WORK_ROOT", w)
    return w


def test_freeze_accepts_features_made_by_the_scripts_on_disk(tmp_path, monkeypatch):
    _work_copy(tmp_path, monkeypatch)
    out = tmp_path / "out"
    assert R.stage_freeze(_ready(out)) == R.EXIT_OK
    assert R.check_freeze(out)


def test_NEGATIVE_freeze_refuses_features_made_by_other_scripts(tmp_path, monkeypatch, capsys):
    w = _work_copy(tmp_path, monkeypatch)
    out = tmp_path / "out"
    a = _ready(out)
    with open(w / R.HASHED_SCRIPTS[1], "a", encoding="utf-8") as fh:
        fh.write("\n# edited after features\n")
    assert R.stage_freeze(a) == R.EXIT_INPUT
    assert R.HASHED_SCRIPTS[1] in capsys.readouterr().err
    assert not (out / "freeze.sha256").exists() and not (out / "frozen").exists()


def test_NEGATIVE_freeze_refuses_features_done_without_script_hashes(tmp_path):
    for bad in (None, {}, "x", {n: "0" * 64 for n in R.HASHED_SCRIPTS}):
        out = tmp_path / f"out{len(str(bad))}"
        a = _ready(out)
        fd = json.loads((out / "features.done").read_text())
        if bad is None:
            fd.pop("scripts")
        else:
            fd["scripts"] = bad
        (out / "features.done").write_text(json.dumps(fd))
        assert R.stage_freeze(a) == R.EXIT_INPUT
        assert not (out / "freeze.sha256").exists()


def test_NEGATIVE_check_freeze_detects_a_changed_file(tmp_path):
    out = tmp_path / "out"
    assert R.stage_freeze(_ready(out)) == R.EXIT_OK
    (out / "features.json").write_text('{"x": 1}')
    with pytest.raises(R.Exit) as e:
        R.check_freeze(out)
    assert e.value.code == R.EXIT_INPUT
    with pytest.raises(R.Exit):
        R.check_freeze(tmp_path / "none")


def test_NEGATIVE_results_without_freeze_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(R, "_clock_ok", lambda: True)
    assert R.stage_results(_args(tmp_path, stage="results")) == R.EXIT_INPUT


def test_NEGATIVE_checkpoint_with_other_freeze_sha_refused(tmp_path, monkeypatch):
    from scripts import volbase_stats as VS
    E = SimpleNamespace(VS=VS)
    monkeypatch.setattr(R, "merged_rows", lambda E, c, f, o: [{"id": "a", "unit": True, "page": "5m",
                                                                 "kind": "aplus", "seg": "rth", "date": "2026-11-01",
                                                                 "symbol": "X"}])
    bd = tmp_path / "blocks"
    bd.mkdir()
    (bd / f"5m_aplus_rth__{R.MEASURES[0]}.json").write_text(json.dumps({"freeze_sha": "OTHER", "block": {}}))
    fe = {"precount": {"5m|aplus|rth": {"cuts": {m: {} for m in R.MEASURES}}}}
    with pytest.raises(R.Exit) as e:
        R.analyze(E, {}, fe, {}, bd, "MINE", draws=10, sets=10, check_clock=False)
    assert e.value.code == R.EXIT_INPUT


# ── precount carries no outcome ──────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_precount_has_no_outcome_tokens():
    fe = {"stride": 1, "offset": 0, "n_rows": 0, "n_units": 0, "unit_table": {}, "excluded": {"unit": 0},
          "precount": {}, "parity": {"t_entry_bar": {"n": 0, "equal": 0}},
          "qb": {"precount": {"snapshots": {}, "stamped_aplus": {}}, "equality": {"n_equal": 0, "n_stamped": 0}}}
    text = R.render_precount(fe)
    for tok in ("R_net", "R_gross", "win15", "stop_out", "pays", "EDGE", "NULL"):
        assert tok not in text


# ── words ────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_count_words_and_declared_sentence():
    assert R.count_words({"qa": {"a": {"primary": {"word": "NULL"}}, "b": {"primary": {"word": "TOO_SMALL"}}},
                          "qb": {"primary": {"word": "TOO_SMALL"}}, "x": [{"word": None}]}) == 4
    s = R.primary_sentence(R.DECLARED_CELL, {"declared": True}, {"n_alerts_all": 102, "n_removed": 20}, {})
    assert "too few to measure" in s and "102" in s


def test_verdict_sentence_names_the_rule_change_and_costs():
    s = R.primary_sentence(R.VERDICT_CELL, {"declared": False, "measure": "v60", "word": "NULL", "pays": False},
                           {}, {"h1": {"gap_net": 0.1}, "h2": {"gap_net": -0.2}})
    assert "flips" in s and "not an out-of-sample test" in s and "lose after costs" in s


def test_jsonable_scrubs_nonfinite():
    assert R._jsonable({"a": float("nan"), "b": float("inf"), "c": (1, 2), "d": date(2026, 12, 8)}) == \
        {"a": None, "b": None, "c": [1, 2], "d": "2026-12-08"}


def test_cache_path_layout(tmp_path):
    p = R._cache_path(tmp_path, "a", "POM", "2026-11-01", "2026-11-20")
    assert p == tmp_path / "cache" / "a" / "POM" / "2026-11-01_2026-11-20.json.gz"
    p.parent.mkdir(parents=True)
    with gzip.open(p, "wt") as fh:
        json.dump(R._df_to_doc(_df()), fh)
    m = R.Minutes(tmp_path, "a")
    assert m.covered("POM", "2026-11-10") and not m.covered("POM", "2026-11-21")
    assert m.frame("POM") is not None and m.frame("NONE") is None


# ── 2026-12-09 audit repairs ─────────────────────────────────────────────────────────────────────────────────────
def _Efull():
    from chart_maps.gajjala import constants as GC
    from scripts import explosive_study as EX
    from scripts import gajjala_study as S
    from scripts import volbase_stats as VS
    from trading import broker_alpaca as BA
    return SimpleNamespace(VS=VS, GC=GC, EX=EX, S=S, BA=BA)


def _coh_fe_outc(eq_flags):
    recs, feats, outc = [], {}, {"rows": {}}
    for i, eq in enumerate(eq_flags):
        rid = f"r{i}"
        recs.append({"id": rid, "page": "5m", "kind": "potential", "seg": "rth", "armed": True,
                     "date": "2026-11-0{}".format(2 + i % 5), "symbol": f"S{i}", "setup": "x", "trigger": 2.0,
                     "stop": 1.9, "r": 0.1, "r_pct": 5.0, "stored": {"same": {"entry": "filled", "outcome": "loss",
                                                                               "fill_px": 2.0}}})
        feats[rid] = {"status": "ok", "unit": True, "excluded": None, "m": {"v60": float(i)}, "T": "x", "T_et": "x",
                      "stratum": "rest"}
        outc["rows"][rid] = {"regrade_equal": eq, "entry": "filled", "filled": True, "outcome": "win",
                             "fill_px": 2.01, "R_net": 1.0, "R_gross": 1.1}
    return {"rows": recs}, {"features": feats}, outc


def test_regrade_mismatch_leaves_every_rate():
    E = _Efull()
    coh, fe, outc = _coh_fe_outc([True, False, None, True])
    rows = R.merged_rows(E, coh, fe, outc)
    by = {r["id"]: r for r in rows}
    assert by["r1"]["unit"] is False and by["r1"]["excluded"] == "regrade_mismatch"
    assert by["r0"]["unit"] and by["r3"]["unit"]
    assert by["r2"]["unit"] and by["r2"]["excluded"] is None        # no stored grade → nothing to compare
    assert [r["id"] for r in E.VS.units(rows, "5m|potential|rth|armed")] == ["r0", "r2", "r3"]
    p = R.parity_block(E, {"parity": {}, "qb": {"equality": {"n_stamped": 0, "n_equal": 0, "mismatch": []}}},
                       outc, rows)
    assert p["regrade"]["mismatch_ids"] == ["r1"] and p["regrade"]["units_excluded"] == 1


def test_NEGATIVE_regrade_mismatch_keeps_an_earlier_exclusion():
    E = _Efull()
    coh, fe, outc = _coh_fe_outc([False])
    fe["features"]["r0"].update(unit=False, excluded="thin")
    rows = R.merged_rows(E, coh, fe, outc)
    assert rows[0]["excluded"] == "thin" and rows[0]["unit"] is False


def test_stored_grade_twin_reads_the_stored_grade_and_lists_mismatches():
    E = _Efull()
    coh, fe, outc = _coh_fe_outc([True, False, True, True])
    rows = R.merged_rows(E, coh, fe, outc)
    kf = E.VS.measure_cut("v60", 1.5, name="h1_q20")
    tw = R.stored_grade_twin(E, rows, "5m|potential|rth|armed", kf)
    assert tw["graded_on"] == "stored" and tw["n_regrade_mismatch"] == 1
    assert tw["removed"]["n_alerts"] == 2 and tw["kept"]["n_alerts"] == 2       # r1 is back in, on its stored grade
    assert tw["removed"]["n_loss"] == 2 and tw["removed"]["stop_rate"] == 1.0  # stored says loss; the regrade says win
    assert tw["mismatch"] == [{"id": "r1", "side": "removed",
                               "stored": {"entry": "filled", "outcome": "loss", "fill_px": 2.0},
                               "regrade": {"entry": "filled", "outcome": "win", "fill_px": 2.01}}]
    assert not any("R_" in k for k in tw["kept"])                            # no R is formed from a stored grade


def test_NEGATIVE_stored_grade_twin_never_takes_other_exclusions():
    E = _Efull()
    coh, fe, outc = _coh_fe_outc([True, True])
    fe["features"]["r1"].update(unit=False, excluded="split")
    rows = R.merged_rows(E, coh, fe, outc)
    tw = R.stored_grade_twin(E, rows, "5m|potential|rth|armed", E.VS.measure_cut("v60", 0.5))
    assert tw["kept"]["n_alerts"] + tw["removed"]["n_alerts"] == 1 and tw["n_regrade_mismatch"] == 0


def test_kept_matched_drops_bars_of_a_regrade_mismatch_unit():
    E = _Efull()
    coh, fe, outc = _coh_fe_outc([True, False, True])
    rows = R.merged_rows(E, coh, fe, outc)
    cell = "5m|potential|rth|armed"
    us = E.VS.units(rows, cell)
    matched = [{"cell": cell, "unit_id": u, "id": f"b{u}"} for u in ("r0", "r1", "r2")]
    assert [m["unit_id"] for m in R.kept_matched(matched, cell, us)] == ["r0", "r2"]


def test_NEGATIVE_kept_matched_never_takes_another_cell_or_an_unknown_unit():
    us = [{"id": "r0"}]
    matched = [{"cell": "5m|aplus|rth", "unit_id": "r0"}, {"cell": "5m|potential|rth|armed", "unit_id": "zz"},
               {"cell": "5m|potential|rth|armed"}]
    assert R.kept_matched(matched, "5m|potential|rth|armed", us) == []
    assert R.kept_matched([], "5m|potential|rth|armed", us) == []


def test_first_print_session_and_listed_prior():
    E = _Efull()
    idx = pd.to_datetime(["2026-11-02 14:00", "2026-11-03 14:00", "2026-11-04 14:00"])
    raw = pd.DataFrame({"volume": [0.0, float("nan"), 5.0]}, index=idx)
    assert R.first_print_session(E, raw) == "2026-11-04"
    assert R.first_print_session(E, raw.iloc[:2]) is None
    assert R.first_print_session(E, None) is None


def test_limits_read_from_features_and_constants():
    E = _Efull()
    fe = {"unit_table": {R.DECLARED_CELL: {"n_units": 77}},
          "precount": {R.DECLARED_CELL: {"measures": {"v60": {"floors": {"h1_q20": {"n_removed": 13}}}}}},
          "qb": {"precount": {"snapshots": {"sessions": 9, "broke_by_ordinal": {"1": 4, "3": 2, "4": 1}}}}}
    lim = R.limits(E, fe)
    assert "77 RTH rings" in lim[0] and "removes 13" in lim[0] and str(E.EX.MIN_BUCKET_N) in lim[0]
    assert "3 third bases broke in 9 sessions" in lim[1]
    assert f"{E.GC.DIVERGENCE_COST_BPS * 100:g}%" in lim[2] and f"${E.GC.DIVERGENCE_SLIP_USD:g}" in lim[2]
    src = Path(R.__file__).read_text()
    for typed_ in ("102 RTH rings", "a bottom fifth of 20", "in 15 sessions", "0.1% + 1¢"):
        assert typed_ not in src


@pytest.mark.parametrize("h1,h2,want", [(None, -0.2, "No sign on H1"), (0.1, None, "No sign on H2"),
                                        (None, None, "No sign on either half")])
def test_NEGATIVE_verdict_sentence_never_says_flips_on_a_missing_half(h1, h2, want):
    s = R.primary_sentence(R.VERDICT_CELL, {"declared": False, "measure": "v60", "word": "NULL", "pays": False},
                           {}, {"h1": {"gap_net": h1}, "h2": {"gap_net": h2}})
    assert want in s and "flips" not in s and "Same sign" not in s
