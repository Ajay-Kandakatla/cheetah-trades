"""Hermetic tests for studies/news_overnight_measure.py (spec news_llm/build/spec.md §3.4, package P3 be-measure).

Synthetic label docs + reaction docs only — no Mongo (conftest refuses a client), no network, no price engine.
Every return is a FRACTION; percent exists only in the *_pct fields, made through C.frac_to_pct.
"""
from __future__ import annotations

import ast
import io
import json
import math
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

from chart_maps import news_overnight_core as C
from studies import news_overnight_measure as M

SRC = Path(M.__file__)
GUARD_MODEL, GUARD_DATE = next(iter(C.NO_MODEL_CUTOFF_GUARD.items()))
NOW = datetime(2027, 6, 1, 3, 0, tzinfo=timezone.utc)


# ── fakes and synthetic data ───────────────────────────────────────────────────────────────────────────────────
class FakeColl:
    def __init__(self, docs=()):
        self.docs = [dict(d) for d in docs]
        self.calls = []

    def _match(self, d, flt):
        return all(d.get(k) == v for k, v in (flt or {}).items())

    def find(self, flt=None, *a, **k):
        self.calls.append(("find", flt))
        return [dict(d) for d in self.docs if self._match(d, flt)]

    def find_one(self, flt=None, *a, **k):
        self.calls.append(("find_one", flt))
        for d in self.docs:
            if self._match(d, flt):
                return dict(d)
        return None

    def insert_one(self, doc):
        self.calls.append(("insert_one", None))
        self.docs.append(dict(doc))

    def kinds(self):
        return {c[0] for c in self.calls}


def _sessions(n, start=None):
    d = start or date.fromisoformat(GUARD_DATE)
    if not C.is_session(d):
        d = C.next_session(d)
    out = []
    while len(out) < n:
        out.append(d)
        d = C.next_session(d)
    return out


def _n(v, si):
    return v(si) if callable(v) else v


def synth(n_sess, *, n_bull=5, n_bear=5, n_none=2, eff=0.01, noise=0.01, pool=40, bull_pool=None, seed=7,
          pubs=("Fool", "Zacks", "Globe"), pub_fn=None, oc_fn=None, live=True, prev_close=50.0, model=GUARD_MODEL,
          start=None):
    rng = np.random.default_rng(seed)
    labels, reacts = [], []
    for si, d in enumerate(_sessions(n_sess, start)):
        s = d.isoformat()
        w0, _ = C.window_for(d)
        t0 = w0.timestamp() + 3600
        spec = (("bull", "YES", "BU", _n(n_bull, si), bull_pool or pool),
                ("bear", "NO", "BE", _n(n_bear, si), pool),
                ("none", "UNKNOWN", "NR", _n(n_none, si), pool))
        k = 0
        for side, word, pre, cnt, pl in spec:
            for i, j in enumerate(rng.choice(pl, cnt, replace=False) if cnt else []):
                sym = "%s%02d" % (pre, j)
                pub = pub_fn(side, i, rng) if pub_fn else pubs[int(rng.integers(len(pubs)))]
                k += 1
                labels.append({"article_id": "mv:%s:%s" % (s, sym), "ticker": sym, "prompt_version": C.NO_PROMPT_VERSION,
                               "session": s, "published_epoch": t0 + k, "publisher": pub, "title": "t " + sym,
                               "url": "https://x.test/" + sym, "name": sym, "label": word, "reason": None,
                               "scored_before_open": live(si, sym) if callable(live) else live, "model": model})
                base = eff if side == "bull" else (-eff if side == "bear" else 0.0)
                oc = oc_fn(side, si, rng) if oc_fn else base + float(rng.normal(0, noise))
                pc = prev_close(si, sym) if callable(prev_close) else prev_close
                reacts.append({"session": s, "symbol": sym, "state": "final", "open": pc, "close": pc * (1 + oc),
                               "prev_close": pc, "gap": float(rng.normal(0, 0.01)), "oc": oc,
                               "basis": "massive_grouped_adjusted"})
    return labels, reacts


def shuffled_within_session(labels, seed=3):
    rng = np.random.default_rng(seed)
    out, by = [], {}
    for d in labels:
        by.setdefault(d["session"], []).append(d)
    for s in sorted(by):
        words = [d["label"] for d in by[s]]
        rng.shuffle(words)
        for d, w in zip(by[s], words):
            out.append(dict(d, label=w))
    return out


def run(labels, reacts, runs=(), seed=M.SEED):
    return M.measure(labels, reacts, list(runs), seed=seed, now=NOW)


# ── the four verdict words ─────────────────────────────────────────────────────────────────────────────────────
def test_planted_effect_reads_edge_at_look_60():
    res = run(*synth(80))
    assert res["study_sessions"] == 80
    assert res["look_sessions"] == 60 and res["read_sessions"] == 60
    assert res["verdict"] == "EDGE"
    assert res["doc"]["verdict"] == "EDGE" and res["doc"]["look_index"] == 0
    assert res["since_look"]["long_short_sessions"] == 20


def test_same_rows_with_totals_shuffled_within_sessions_read_null():
    labels, reacts = synth(80)
    res = run(shuffled_within_session(labels), reacts)
    assert res["look_sessions"] == 60
    assert res["verdict"] == "NULL"


def test_small_effect_clears_gross_not_10_bps_is_edge_before_costs():
    res = run(*synth(70, eff=0.00075, noise=0.0003))
    p = res["primary"]
    assert p["gross"] > 0 and p["net10"] < 0
    assert res["verdict"] == "EDGE_BEFORE_COSTS"


@pytest.mark.parametrize("kw,ok_kw", [
    (dict(n_sess=59), dict(n_sess=60)),
    (dict(n_sess=60, n_bear=lambda si: 4 if si < 19 else 3), dict(n_sess=60, n_bear=lambda si: 4 if si < 20 else 3)),
    (dict(n_sess=60, bull_pool=29), dict(n_sess=60, bull_pool=30)),
])
def test_tiny_n_reads_too_small_and_the_floor_itself_does_not(kw, ok_kw):
    n = kw.pop("n_sess")
    res = run(*synth(n, **kw))
    assert res["verdict"] == "too_small"
    if n == 59:
        assert res["look_sessions"] is None and res["doc"]["look_sessions"] is None
    else:
        c = res["counts"]
        assert c["bear_names"] == 199 or c["bull_symbols"] == 29
    n2 = ok_kw.pop("n_sess")
    res2 = run(*synth(n2, **ok_kw))
    assert res2["verdict"] == "EDGE"


def test_significant_negative_effect_is_null_and_reported_inverted():
    res = run(*synth(70, eff=-0.01))
    assert res["verdict"] == "NULL"
    assert res["inverted"] is True
    assert "inverted" in M.report_md(res)
    plain = run(*synth(70))
    assert plain["inverted"] is False and "inverted" not in M.report_md(plain)


# ── determinism ────────────────────────────────────────────────────────────────────────────────────────────────
def _main_json(tmp_path, labels, reacts, name, *extra):
    p = tmp_path / name
    out = io.StringIO()
    rc = M.main(["--json", str(p), *extra], stdout=out, labels=FakeColl(labels), reactions=FakeColl(reacts),
                runs=FakeColl([]), now=NOW)
    assert rc == 0
    assert len(out.getvalue().strip().splitlines()) == 1
    return p.read_bytes()


def test_two_runs_are_byte_identical_and_another_seed_differs(tmp_path):
    labels, reacts = synth(64)
    a = _main_json(tmp_path, labels, reacts, "a.json")
    b = _main_json(tmp_path, labels, reacts, "b.json")
    c = _main_json(tmp_path, labels, reacts, "c.json", "--seed", "7")
    assert a == b
    assert a != c
    json.loads(a)


# ── placebo invariants ─────────────────────────────────────────────────────────────────────────────────────────
def _panel():
    labels, reacts = synth(6, pubs=("A", "B"))
    rows, _ = M.build_rows(labels, reacts)
    rows[0]["pub_key"] = "LONE"
    return M._Panel(rows)


def test_session_placebo_keeps_every_session_multiset_of_returns_and_totals():
    P = _panel()
    val0 = P.val.copy()
    perm = M._permuted_totals(P, P.strata("session"), np.random.default_rng(1), 200)
    assert np.array_equal(P.val, val0)
    moved = False
    for d in range(perm.shape[0]):
        for s in range(P.n_s):
            m = P.s_idx == s
            assert sorted(perm[d, m]) == sorted(P.total[m])
        moved = moved or not np.array_equal(perm[d], P.total)
    assert moved


def test_session_publisher_placebo_keeps_strata_and_a_lone_row_never_moves():
    P = _panel()
    st = P.strata("session_publisher")
    perm = M._permuted_totals(P, st, np.random.default_rng(2), 200)
    for d in range(perm.shape[0]):
        for k in np.unique(st):
            m = st == k
            assert sorted(perm[d, m]) == sorted(P.total[m])
    lone = [i for i in range(P.n) if (st == st[i]).sum() == 1]
    assert 0 in lone
    for i in lone:
        assert np.all(perm[:, i] == P.total[i])
    expect = float(np.mean([(st == st[i]).sum() >= 2 for i in range(P.n)]))
    assert M._movable(st) == pytest.approx(expect)
    _, mov = M.placebo_p(P.rows, M.long_short, np.random.default_rng(3), strata="session_publisher", draws=20)
    assert mov == pytest.approx(expect)


# ── [C7] the second placebo and the second CI ──────────────────────────────────────────────────────────────────
def test_publisher_effect_alone_blocks_edge_when_every_stratum_is_a_singleton():
    def pub(side, i, rng):
        return {"bull": "A-wire-%d" % i, "bear": "B-wire-%d" % i, "none": "C-wire-%d" % i}[side]
    res = run(*synth(70, pub_fn=pub))
    p = res["primary"]
    assert p["placebo_p"] < M.ALPHA_LOOK
    assert p["placebo_pub_p"] == 1.0 and p["placebo_pub_movable"] == 0.0
    assert res["verdict"] == "NULL"


def test_publisher_effect_alone_blocks_edge_when_publishers_are_shared():
    def pub(side, i, rng):
        return {"bull": "A", "bear": "B", "none": "C"}[side]
    res = run(*synth(70, pub_fn=pub))
    p = res["primary"]
    assert p["placebo_p"] < M.ALPHA_LOOK
    assert p["placebo_pub_movable"] == 1.0 and p["placebo_pub_p"] >= M.ALPHA_LOOK
    assert res["verdict"] == "NULL"


def test_symbol_ci_clear_with_session_ci_straddling_zero_is_not_edge():
    extreme = {5, 25, 45}

    def oc(side, si, rng):
        if side == "none":
            return float(rng.normal(0, 0.0002))
        big = si in extreme
        base = (0.1 if big else -0.0005) * (1 if side == "bull" else -1)
        return base + float(rng.normal(0, 0.0002))
    res = run(*synth(60, oc_fn=oc))
    p = res["primary"]
    assert p["gross_ci_lo"] > 0 and p["ci_lo"] > 0
    assert p["ci_sess_lo"] < 0
    assert res["verdict"] != "EDGE"


def _primary(**over):
    p = {"gross": 0.004, "net10": 0.002, "ci_lo": 0.001, "ci_hi": 0.003, "ci_sess_lo": 0.001, "ci_sess_hi": 0.003,
         "gross_ci_lo": 0.003, "gross_ci_hi": 0.005, "gross_ci_sess_lo": 0.003, "gross_ci_sess_hi": 0.005,
         "placebo_p": 0.001, "placebo_pub_p": 0.001}
    p.update(over)
    return p


BIG = {"sessions": 60, "bull_names": 200, "bear_names": 200, "bull_symbols": 30, "bear_symbols": 30}


def test_decide_needs_all_five_and_each_one_alone_blocks():
    assert M.decide(_primary(), BIG, alpha=M.ALPHA_LOOK) == "EDGE"
    assert M.decide(_primary(ci_sess_lo=-0.0001), BIG, alpha=M.ALPHA_LOOK) == "EDGE_BEFORE_COSTS"
    assert M.decide(_primary(ci_sess_lo=-0.0001, gross_ci_sess_lo=-0.0001), BIG, alpha=M.ALPHA_LOOK) == "NULL"
    assert M.decide(_primary(placebo_pub_p=0.5), BIG, alpha=M.ALPHA_LOOK) == "NULL"
    assert M.decide(_primary(placebo_p=float("nan")), BIG, alpha=M.ALPHA_LOOK) == "NULL"
    assert M.decide(_primary(net10=-0.001, ci_lo=-0.002), BIG, alpha=M.ALPHA_LOOK) == "EDGE_BEFORE_COSTS"
    assert M.decide(_primary(gross_ci_lo=None, ci_lo=None), BIG, alpha=M.ALPHA_LOOK) == "NULL"
    for k in BIG:
        small = dict(BIG, **{k: BIG[k] - 1})
        assert M.decide(_primary(), small, alpha=M.ALPHA_LOOK) == "too_small"


def test_an_effect_that_clears_alpha_005_but_not_the_look_alpha_is_null():
    pr = _primary(placebo_p=0.03, placebo_pub_p=0.03)
    assert M.decide(pr, BIG, alpha=M.ALPHA) == "EDGE"
    assert M.decide(pr, BIG, alpha=M.ALPHA_LOOK) == "NULL"


# ── [C6] looks ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_look_constants_and_look_for():
    assert M.LOOK_SESSIONS == (60, 120, 240, 480, 960)
    assert M.LOOK_SESSIONS == tuple(M.NO_MIN_SESSIONS * 2 ** k for k in range(M.NO_LOOKS))
    assert M.look_for(59) is None and M.look_for(0) is None
    assert M.look_for(60) == 60 and M.look_for(119) == 60 and M.look_for(120) == 120
    assert M.look_for(5000) == 960
    assert M.ALPHA_LOOK == M.ALPHA / M.NO_LOOKS


def test_sessions_after_the_look_never_move_the_primary():
    labels, reacts = synth(100)
    a = run(labels, reacts)
    order = sorted({r["session"] for r in reacts})
    late = set(order[60:])
    changed = [dict(r, oc=r["oc"] * -3 + 0.05) if r["session"] in late else r for r in reacts]
    b = run(labels, changed)
    assert a["look_sessions"] == b["look_sessions"] == 60
    assert json.dumps(a["doc"]["primary"], sort_keys=True) == json.dumps(b["doc"]["primary"], sort_keys=True)
    assert a["doc"]["alpha"] == M.ALPHA_LOOK and a["doc"]["ci_level_pct"] == 99
    early = set(order[:1])
    c = run(labels, [dict(r, oc=r["oc"] + 0.05) if r["session"] in early and r["symbol"].startswith("BU") else r
                     for r in reacts])
    assert json.dumps(c["doc"]["primary"], sort_keys=True) != json.dumps(a["doc"]["primary"], sort_keys=True)


def _main_write(labels, reacts, verdicts, *extra):
    out = io.StringIO()
    rc = M.main(["--write", *extra], stdout=out, labels=FakeColl(labels), reactions=FakeColl(reacts),
                runs=FakeColl([]), verdicts=verdicts, now=NOW)
    assert rc == 0
    lines = out.getvalue().strip().splitlines()
    assert len(lines) == 1
    return json.loads(lines[0])


def test_write_twice_at_the_same_look_inserts_once():
    labels, reacts = synth(62)
    v = FakeColl()
    first = _main_write(labels, reacts, v)
    second = _main_write(labels, reacts, v)
    assert first["written"] is True
    assert second == dict(second, written=False, reason="look_already_written")
    assert [c[0] for c in v.calls].count("insert_one") == 1
    assert v.docs[0]["look_sessions"] == 60 and "_id" not in v.docs[0]


def test_before_the_first_look_every_write_inserts_a_too_small_doc():
    labels, reacts = synth(20)
    v = FakeColl()
    for _ in range(2):
        assert _main_write(labels, reacts, v)["written"] is True
    assert [c[0] for c in v.calls].count("insert_one") == 2
    assert all(d["verdict"] == "too_small" and d["look_sessions"] is None for d in v.docs)


def test_without_write_the_verdicts_store_sees_no_call_and_inputs_see_no_write(tmp_path):
    labels, reacts = synth(10)
    lc, rc_, ru, v = FakeColl(labels), FakeColl(reacts), FakeColl([]), FakeColl()
    out = io.StringIO()
    assert M.main(["--out", str(tmp_path / "r.md")], stdout=out, labels=lc, reactions=rc_, runs=ru, verdicts=v,
                  now=NOW) == 0
    assert v.calls == []
    for f in (lc, rc_, ru):
        assert f.kinds() <= {"find"}
    assert lc.calls == [("find", {"prompt_version": C.NO_PROMPT_VERSION})]
    assert ru.calls == [("find", {"kind": "settle"})]
    assert (tmp_path / "r.md").read_text().startswith("# ")


# ── legs, costs, units ─────────────────────────────────────────────────────────────────────────────────────────
def test_a_session_with_one_name_on_a_leg_is_skipped_counted_and_not_a_study_session():
    labels, reacts = synth(5)
    thin_s = sorted({d["session"] for d in labels})[2]
    bears = [d for d in labels if d["session"] == thin_s and d["label"] == "NO"]
    drop = {d["ticker"] for d in bears[1:]}
    labels = [d for d in labels if not (d["session"] == thin_s and d["ticker"] in drop)]
    rows, _ = M.build_rows(labels, reacts)
    assert thin_s not in M.study_sessions(rows)
    assert len(M.study_sessions(rows)) == 4
    assert M.long_short(rows)[1] == 4
    res = run(labels, reacts)
    assert res["thin_leg_sessions"] == 1


def _flat_rows(n_sess=60, half=0.0017):
    labels, reacts = synth(n_sess, n_bull=2, n_bear=2, n_none=0,
                           oc_fn=lambda side, si, rng: half if side == "bull" else -half)
    return labels, reacts


def test_costs_in_fractions_and_the_pct_fields():
    labels, reacts = _flat_rows()
    rows, _ = M.build_rows(labels, reacts)
    g, n = M.long_short(rows)
    assert n == 60 and g == pytest.approx(0.0034, abs=1e-12)
    for bps in M.COSTS_BPS:
        assert M.long_short(rows, bps)[0] == pytest.approx(g - 2 * C.bps_to_frac(bps), abs=1e-15)
        lo0 = M.long_only(rows)[0]
        assert M.long_only(rows, bps)[0] == pytest.approx(lo0 - C.bps_to_frac(bps), abs=1e-15)
    res = run(labels, reacts)
    assert res["doc"]["primary"]["gross_pct"] == 0.34
    vv = C.verdict_view(dict(res["doc"], verdict="NULL", look_sessions=60))
    assert vv is not None and "+0.34%" in vv["line"]
    planted = run(*synth(70))
    gp = planted["doc"]["primary"]["gross_pct"]
    assert 1.5 < gp < 2.5


def test_net_cis_are_the_gross_cis_shifted_by_the_round_trips():
    res = run(*synth(64))
    for key, rt in (("primary", 2), ("long_only", 1)):
        b = res[key]
        c = rt * C.bps_to_frac(M.VERDICT_COST_BPS)
        assert b["ci_lo"] == pytest.approx(b["gross_ci_lo"] - c, abs=1e-12)
        assert b["ci_sess_hi"] == pytest.approx(b["gross_ci_sess_hi"] - c, abs=1e-12)
        assert b["net10"] == pytest.approx(b["gross"] - c, abs=1e-12)


# ── build_rows ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_build_rows_drops_and_counts():
    before = C.prev_session(date.fromisoformat(GUARD_DATE))
    lb_guard, rc_guard = synth(1, start=before)
    labels, reacts = synth(3)
    s0 = labels[0]["session"]
    bull0 = [d["ticker"] for d in labels if d["session"] == s0 and d["label"] == "YES"]
    bear0 = [d["ticker"] for d in labels if d["session"] == s0 and d["label"] == "NO"]
    reacts = [r for r in reacts if not (r["session"] == s0 and r["symbol"] == bull0[0])]
    reacts = [dict(r, state="no_bars", oc=None) if (r["session"] == s0 and r["symbol"] == bear0[0]) else r
              for r in reacts]
    labels = [dict(d, scored_before_open=False) if d["ticker"] == bull0[1] and d["session"] == s0 else d
              for d in labels]
    check = [dict(d, prompt_version=C.NO_CHECK_VERSION, session=d["session"], ticker="CHK" + d["ticker"])
             for d in labels[:5]]
    rows, info = M.build_rows(lb_guard + labels + check, rc_guard + reacts)
    d = info["drops"]
    assert d["before_guard"] == len({x["ticker"] for x in lb_guard})
    assert d["unsettled"] == 1 and d["no_bars"] == 1
    assert not any(r["symbol"].startswith("CHK") for r in rows)
    assert all(r["session"] >= GUARD_DATE for r in rows)
    cov = info["coverage"]
    assert cov["bull"] == {"name_sessions": 15, "final": 14, "no_bars": 0, "unsettled": 1}
    assert cov["bear"] == {"name_sessions": 15, "final": 14, "no_bars": 1, "unsettled": 0}
    by = {(r["session"], r["symbol"]): r for r in rows}
    assert by[(s0, bull0[1])]["live"] is False
    assert by[(s0, bull0[2])]["live"] is True
    rmap = {(r["session"], r["symbol"]): r for r in reacts}
    for k, r in by.items():
        assert r["oc"] is rmap[k]["oc"] or r["oc"] == rmap[k]["oc"]


def test_unknown_model_has_no_floor_but_a_known_model_in_the_mix_does():
    before = C.prev_session(date.fromisoformat(GUARD_DATE))
    lb, rc = synth(1, start=before, model="someone/else:7b")
    rows, info = M.build_rows(lb, rc)
    assert info["drops"]["before_guard"] == 0 and rows
    mixed = lb + [dict(lb[0], article_id="mv:other", model=GUARD_MODEL)]
    rows2, info2 = M.build_rows(mixed, rc)
    assert info2["drops"]["before_guard"] == 1
    assert lb[0]["ticker"] not in {r["symbol"] for r in rows2}


def test_check_version_labels_alone_give_no_rows():
    labels, reacts = synth(3)
    rows, _ = M.build_rows([dict(d, prompt_version=C.NO_CHECK_VERSION) for d in labels], reacts)
    assert rows == []
    res = run([dict(d, prompt_version=C.NO_CHECK_VERSION) for d in labels], reacts)
    assert res["counts"]["bull_names"] == 0 and res["verdict"] == "too_small"


# ── splits, census, gap block, report ──────────────────────────────────────────────────────────────────────────
def test_splits_census_and_the_non_tradable_gap_block():
    labels, reacts = synth(8, live=lambda si, sym: si % 2 == 0,
                           prev_close=lambda si, sym: 3.0 if sym.endswith(("0", "2", "4")) else 40.0)
    sessions = sorted({d["session"] for d in labels})
    late = []
    for d in labels:
        if d["session"] == sessions[0] and d["label"] == "YES":
            et = datetime.combine(date.fromisoformat(d["session"]), time(9, 10), C.ET)
            late.append(d["ticker"])
            d["published_epoch"] = et.timestamp()
    runs = [
        {"kind": "settle", "session": sessions[0], "started_at_epoch": 200.0,
         "census": {"eligible": 9, "live_scored": 1, "missed_at_open": 8,
                    "by_hour": [{"hour_et": 7, "eligible": 9, "live_scored": 1}]}},
        {"kind": "settle", "session": sessions[0], "started_at_epoch": 100.0,
         "census": {"eligible": 5, "live_scored": 3, "missed_at_open": 2,
                    "by_hour": [{"hour_et": 8, "eligible": 2, "live_scored": 1},
                                {"hour_et": 17, "eligible": 3, "live_scored": 2}]}},
        {"kind": "settle", "session": sessions[1], "started_at_epoch": 50.0, "census": None},
        {"kind": "settle", "session": "2030-01-02", "started_at_epoch": 10.0,
         "census": {"eligible": 7, "live_scored": 0, "missed_at_open": 7,
                    "by_hour": [{"hour_et": 20, "eligible": 7, "live_scored": 0}]}},
    ]
    res = run(labels, reacts, runs)
    sp = res["splits"]
    assert set(sp) == {"live", "backfill", "price_le_5", "price_gt_5", "cut_0900", "cut_0930"}
    assert sp["live"]["names"] + sp["backfill"]["names"] == sp["cut_0930"]["names"]
    assert sp["live"]["names"] > 0 and sp["backfill"]["names"] > 0
    assert sp["price_le_5"]["names"] + sp["price_gt_5"]["names"] == sp["cut_0930"]["names"]
    assert sp["price_le_5"]["names"] > 0 and sp["price_gt_5"]["names"] > 0
    assert sp["cut_0900"]["names"] == sp["cut_0930"]["names"] - len(late)
    assert res["census"] == [{"hour_et": 17, "eligible": 3, "live_scored": 2, "missed": 1},
                             {"hour_et": 8, "eligible": 2, "live_scored": 1, "missed": 1}]
    md = M.report_md(res)
    assert "NON-TRADABLE" in md
    assert "Since the look" not in md
    for word in ("live", "backfill", "09:00 cut", "prior close <= $5", "hour ET"):
        assert word in md
    assert "bounce" not in md.lower()


def test_census_table_window_order_and_session_filter():
    runs = [{"kind": "settle", "session": "2026-12-18", "started_at_epoch": 1,
             "census": {"by_hour": [{"hour_et": 9, "eligible": 1, "live_scored": 0},
                                    {"hour_et": 0, "eligible": 2, "live_scored": 2},
                                    {"hour_et": 16, "eligible": 4, "live_scored": 4}]}},
            {"kind": "run", "session": "2026-12-18", "census": {"by_hour": [{"hour_et": 1, "eligible": 9}]}}]
    t = M.census_table(runs)
    assert [h["hour_et"] for h in t] == [16, 0, 9]
    assert t[-1] == {"hour_et": 9, "eligible": 1, "live_scored": 0, "missed": 1}
    assert M.census_table(runs, sessions={"2026-12-17"}) == []
    assert M.census_table([]) == []


def test_report_after_a_look_has_the_since_block_and_the_sample_size_note():
    res = run(*synth(66))
    md = M.report_md(res)
    assert "Since the look — descriptive, no verdict" in md
    assert "t ≈ Sharpe × √years" in md and "~2.7 years" in md and "~6.6 years" in md
    assert "**EDGE**" in md
    assert "99%" in md and "95%" in md


# ── round trip through C.verdict_view ──────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("make,word", [
    (lambda: synth(20), "too_small"),
    (lambda: (lambda lb_rc: (shuffled_within_session(lb_rc[0]), lb_rc[1]))(synth(64)), "NULL"),
    (lambda: synth(64, eff=0.00075, noise=0.0003), "EDGE_BEFORE_COSTS"),
    (lambda: synth(64), "EDGE"),
])
def test_verdict_doc_round_trips_through_verdict_view(make, word):
    labels, reacts = make()
    res = run(labels, reacts)
    doc = json.loads(json.dumps(res["doc"], allow_nan=False))
    assert doc["verdict"] == word
    vv = C.verdict_view(doc)
    assert vv is not None and vv["verdict"] == word
    assert vv["badge"] == C.VERDICT_BADGES[word]
    if word == "too_small":
        assert vv["line"].startswith("too small to read yet (n = ")
    else:
        assert "read at 60 sessions" in vv["line"] and "99% CI" in vv["line"]
        assert vv["as_of_session"] == max(d["session"] for d in labels)
    for k in ("gross_pct", "net10_pct", "ci_lo_pct", "ci_hi_pct", "ci_sess_lo_pct", "ci_sess_hi_pct",
              "gross_ci_lo_pct", "gross_ci_hi_pct", "placebo_p", "placebo_pub_p", "placebo_pub_movable",
              "n_sessions", "n_long", "n_short", "n_symbols_long", "n_symbols_short"):
        assert k in doc["primary"] and k in doc["long_only"]
    for k in ("kind", "written_at_iso", "as_of_session", "prompt_version", "models", "verdict", "look_sessions",
              "look_index", "alpha", "ci_level_pct", "coverage", "min_required", "seed", "draws"):
        assert k in doc
    assert doc["models"] == [GUARD_MODEL] and doc["prompt_version"] == C.NO_PROMPT_VERSION
    assert doc["min_required"] == {"sessions": M.NO_MIN_SESSIONS, "names": M.NO_MIN_NAMES,
                                   "symbols": M.NO_MIN_SYMBOLS}


# ── CLI and store ──────────────────────────────────────────────────────────────────────────────────────────────
def test_store_down_under_pytest_exits_3_with_one_line():
    out = io.StringIO()
    assert C.coll(C.LABELS) is None
    assert M.main([], stdout=out) == 3
    assert json.loads(out.getvalue()) == {"ok": False, "reason": "store_down"}


def test_bad_args_exit_2():
    out = io.StringIO()
    assert M.main(["--seed", "x"], stdout=out, labels=FakeColl(), reactions=FakeColl(), runs=FakeColl()) == 2
    assert json.loads(out.getvalue().strip().splitlines()[-1])["reason"] == "bad_args"


def test_empty_store_reads_too_small_with_no_nan(tmp_path):
    out = io.StringIO()
    p = tmp_path / "e.json"
    assert M.main(["--json", str(p), "--out", str(tmp_path / "e.md")], stdout=out, labels=FakeColl(),
                  reactions=FakeColl(), runs=FakeColl(), now=NOW) == 0
    res = json.loads(p.read_text())
    assert res["verdict"] == "too_small"
    vv = C.verdict_view(res["doc"])
    assert vv["line"] == "too small to read yet (n = 0 sessions · 0 bullish / 0 bearish name-sessions)"


# ── source guards [C2] ─────────────────────────────────────────────────────────────────────────────────────────
def test_source_names_no_price_engine_and_imports_the_core():
    src = SRC.read_text()
    for bad in ("bulk_cached_frames", "load_prices", "grouped_daily", "bounce"):
        assert bad not in src
    tree = ast.parse(src)
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            mods.add(node.module or "")
    assert not any(m.startswith("sepa") for m in mods)
    assert not any(m.split(".")[0] in ("pymongo", "pandas", "llm", "fastapi") for m in mods)
    assert "chart_maps" in mods
    assert "C.bps_to_frac(" in src and "C.frac_to_pct(" in src and "C.aggregate(" in src
    assert "C.verdict_view(" in src and "C.cutoff_guard(" in src


def test_constants_pinned():
    assert (M.NO_MIN_SESSIONS, M.NO_MIN_NAMES, M.NO_MIN_SYMBOLS) == (60, 200, 30)
    assert M.MIN_LEG_NAMES == 2 and M.NO_LOOKS == 5 and M.ALPHA == 0.05
    assert (M.PLACEBO_DRAWS, M.BOOT_DRAWS, M.SEED) == (1000, 2000, 20261220)
    assert M.COSTS_BPS == (5, 10, 20) and M.VERDICT_COST_BPS == 10
    assert M.PRICE_SPLIT_USD == 5.0 and M.STUDY_CUT_ET == time(9, 0)
    assert M.VERDICTS == tuple(C.VERDICT_BADGES)
