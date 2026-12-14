"""🇸🇪 Qullamaggie study — round-2 audit fixes (prereg §14, 2026-12-13 late evening). Hermetic: no network, no Mongo.

1. The 1-minute basis is read on the session's RTH 1-minute OPEN / HIGH / LOW against the store's open / high / low
   (prices known at or after the fill — never the closing auction), with drop10_tab.PREV_CLOSE_TOL_PCT (1.0%). Store
   basis -> as-is; printed basis -> rescaled by Panel.factor_of; neither -> refused. Events and placebos alike; the
   run counts as-is / rescaled / refused per group and prints them.
3. The tab serves the matched-entry difference in % net only; Δ R is his call — not served.
4. scripts/qullamaggie_measured.json ships only on his word: absent, the tab reads NOT MEASURED / pending his word.
5. The frozen minute-b fail-volume rows read on the printed basis are listed (information only, nothing re-frozen).
"""
from __future__ import annotations

import json

import numpy as np
import pytest

from chart_maps import drop10_tab as D10
from chart_maps import qulla_tab as QT
from scripts import qulla_study_sim as SIM
from scripts import qullamaggie_study as Q
from tests.test_qulla_tab_2026_12_13 import NOW, _fam, _measured, no_measured  # noqa: F401  (fixture)
from tests.test_qulla_tab_2026_12_13 import world as tab_world  # noqa: F401  (fixture)
from tests.test_qullamaggie_study_2026_12_13 import feat, make_world, mc_world, synthetic_minutes  # noqa: F401
from tests.test_qullamaggie_study_2026_12_13 import results  # noqa: F401  (fixture)


@pytest.fixture(scope="module")
def world():
    return make_world()


def _store(P, r, i):
    a = P.row(r)
    k = Q.kpos(a, i)
    return {x: float(a[x][k]) for x in ("o", "h", "l", "c")}


def _exact(P, r, i):
    """The synthetic day with its RTH high / low clipped to the store's (the synthetic wicks are +/- 0.01%)."""
    a = SIM.minute_arrays(synthetic_minutes(P)(P.name_of(r, i), P.days[i]))
    s = _store(P, r, i)
    out = dict(a)
    out["h"] = np.minimum(a["h"], s["h"])
    out["l"] = np.maximum(a["l"], s["l"])
    return out


def _scaled(a, px, vol=1.0):
    out = dict(a)
    for k in ("o", "h", "l", "c"):
        out[k] = np.asarray(a[k], float) * px
    out["v"] = np.asarray(a["v"], float) * vol
    return out


def _rth_last(a, day) -> int:
    b = SIM.bounds_ms(day)
    return int(np.nonzero((a["t"] >= b["open"]) & (a["t"] < b["close"]))[0][-1])


def _close_off(P, r, i, a):
    """The last RTH close moved inside the day's range to the store price furthest from the store close (the
    closing auction off; open / high / low untouched)."""
    s = _store(P, r, i)
    target = max((s["l"], s["h"]), key=lambda x: abs(x / s["c"] - 1))
    out = {k: np.array(v, copy=True) for k, v in a.items()}
    j = _rth_last(out, P.days[i])
    out["c"][j] = target
    return out, target


def _rs(P, info):
    r = P.row_of("RS")
    i = info["split_day"] - 10                         # before the 1:10 execution -> factor 0.1
    assert P.factor_of(r)(i) == pytest.approx(0.1)
    return r, i


def _filler(P):
    r = P.row_of("F00")
    assert P.factor_of(r)(200) == 1.0
    return r, 200


class _Loader:
    """A MinuteCache loader: the synthetic day with a per-symbol transform of the frame."""

    def __init__(self, P, fn):
        self.base, self.fn = synthetic_minutes(P), fn

    def __call__(self, sym, day):
        f = self.base(sym, day)
        return None if f is None else self.fn(sym, day, f.copy())


def _px(mult, *, close_to=None):
    def fn(_sym, _day, f):
        for k in ("open", "high", "low", "close"):
            f[k] = f[k] * mult
        f["volume"] = f["volume"] / mult
        if close_to is not None:
            f.iloc[-1, f.columns.get_loc("close")] = close_to * mult
        return f
    return fn


def _mc(tmp, P, sym, i, fn):
    mc = Q.MinuteCache(tmp, _Loader(P, fn))
    assert mc.get(sym, P.days[i]) is not None
    return mc


# ── the tolerance ───────────────────────────────────────────────────────────────────────────────────────────────
def test_tolerance_is_drop10_prev_close_tol_one_percent():
    assert Q.SCALE_TOL_PCT == D10.PREV_CLOSE_TOL_PCT == 1.0


def test_minute_rth_ohl_reads_first_rth_open_and_rth_extremes(world):
    P, _info = world
    r, i = _filler(P)
    a = _exact(P, r, i)
    s = _store(P, r, i)
    o, h, l = Q.minute_rth_ohl(a, P.days[i])
    assert (o, h, l) == pytest.approx((s["o"], s["h"], s["l"]))
    b = SIM.bounds_ms(P.days[i])
    pre = a["t"] < b["open"]
    spiked = {k: np.array(v, copy=True) for k, v in a.items()}
    spiked["h"][pre] = s["h"] * 5                       # premarket is not read
    spiked["l"][pre] = s["l"] / 5
    assert Q.minute_rth_ohl(spiked, P.days[i]) == pytest.approx((s["o"], s["h"], s["l"]))


# ── 1. OHL on the store basis, close off -> kept as-is ──────────────────────────────────────────────────────────
@pytest.mark.parametrize("name", ["filler", "split"])
def test_ohl_match_with_close_off_is_kept_as_is(world, name):
    P, info = world
    r, i = _filler(P) if name == "filler" else _rs(P, info)
    a, target = _close_off(P, r, i, _exact(P, r, i))
    s = _store(P, r, i)
    assert abs(target / s["c"] - 1) * 100 > Q.SCALE_TOL_PCT          # the close alone would have refused it
    got, st = Q.basis_of(P, r, i, a)
    assert st == Q.BASIS_AS_IS and got is a
    assert Q.on_store_basis(P, r, i, a) == (a, None)


# ── 2. printed-basis split -> rescaled ──────────────────────────────────────────────────────────────────────────
def test_printed_basis_split_is_rescaled_even_with_its_close_off(world):
    P, info = world
    r, i = _rs(P, info)
    adj, _t = _close_off(P, r, i, _exact(P, r, i))
    printed = _scaled(adj, 0.1, 1 / 0.1)
    got, st = Q.basis_of(P, r, i, printed)
    assert st == Q.BASIS_RESCALED
    for k in ("o", "h", "l", "c", "v"):
        np.testing.assert_allclose(got[k], adj[k], rtol=1e-12)
    np.testing.assert_array_equal(got["t"], adj["t"])


def test_neg_no_split_name_off_scale_is_never_rescaled(world):
    P, _info = world
    r, i = _filler(P)
    for px in (0.1, 10.0, 1.05, 0.95):
        got, st = Q.basis_of(P, r, i, _scaled(_exact(P, r, i), px))
        assert got is None and st == Q.BASIS_REFUSED


# ── 3. neither -> refused (all three of O / H / L must agree on ONE basis) ──────────────────────────────────────
@pytest.mark.parametrize("field", ["o", "h", "l"])
def test_neg_one_of_open_high_low_off_is_refused(world, field):
    P, _info = world
    r, i = _filler(P)
    a = {k: np.array(v, copy=True) for k, v in _exact(P, r, i).items()}
    b = SIM.bounds_ms(P.days[i])
    rth = np.nonzero((a["t"] >= b["open"]) & (a["t"] < b["close"]))[0]
    off = 1 + 2 * Q.SCALE_TOL_PCT / 100
    if field == "o":                                   # only the first RTH open moves (h / l are read on h / l)
        a["o"][rth[0]] *= off
    elif field == "h":
        a["h"][rth] = np.where(a["h"][rth] == a["h"][rth].max(), a["h"][rth] * off, a["h"][rth])
    else:
        a["l"][rth] = np.where(a["l"][rth] == a["l"][rth].min(), a["l"][rth] / off, a["l"][rth])
    got, st = Q.basis_of(P, r, i, a)
    assert got is None and st == Q.BASIS_REFUSED
    assert Q.on_store_basis(P, r, i, a) == (None, Q.SCALE_MISMATCH)


def test_neg_split_name_on_neither_basis_is_refused(world):
    P, info = world
    r, i = _rs(P, info)
    got, st = Q.basis_of(P, r, i, _scaled(_exact(P, r, i), 3.0))
    assert got is None and st == Q.BASIS_REFUSED


def test_neg_mixed_basis_is_refused(world):
    """Open and high on the store basis, low on the printed one -> refused (never half-rescaled)."""
    P, info = world
    r, i = _rs(P, info)
    a = {k: np.array(v, copy=True) for k, v in _exact(P, r, i).items()}
    b = SIM.bounds_ms(P.days[i])
    rth = (a["t"] >= b["open"]) & (a["t"] < b["close"])
    a["l"][rth & (a["l"] == a["l"][rth].min())] *= 0.1
    got, st = Q.basis_of(P, r, i, a)
    assert got is None and st == Q.BASIS_REFUSED


def test_no_rth_bar_counts_no_rth_and_is_left_to_the_entry_finder(world):
    P, _info = world
    r, i = _filler(P)
    a = _exact(P, r, i)
    pre = a["t"] < SIM.bounds_ms(P.days[i])["open"]
    only_pre = {k: v[pre] for k, v in a.items()}
    got, st = Q.basis_of(P, r, i, only_pre)
    assert st == Q.BASIS_NO_RTH and got is only_pre


# ── placebos are treated identically, and the run counts them ──────────────────────────────────────────────────
@pytest.mark.parametrize("case,mult,close_off,want", [
    ("close_off", 1.0, True, Q.BASIS_AS_IS),
    ("printed", 0.1, False, Q.BASIS_RESCALED),
    ("neither", 3.0, False, Q.BASIS_REFUSED),
])
def test_event_and_placebo_paths_read_the_same_basis(world, tmp_path, case, mult, close_off, want):
    P, info = world
    r, i = _rs(P, info)
    s = _store(P, r, i)
    target = max((s["l"], s["h"]), key=lambda x: abs(x / s["c"] - 1)) if close_off else None
    mc = _mc(tmp_path, P, "RS", i, _px(mult, close_to=target))
    t_ev, t_pc, t_bo = Q.new_basis_tally(), Q.new_basis_tally(), Q.new_basis_tally()
    ev = Q.ep_trade(P, r, i, mc, tally=t_ev)
    pc = Q.ep_placebo_trade(P, r, i, mc, tally=t_pc)
    bo = Q.breakout_trade(P, r, i, 1.0, 5.0, mc, tally=t_bo)
    assert t_ev == t_pc == t_bo == dict(Q.new_basis_tally(), **{want: 1})
    if want == Q.BASIS_REFUSED:
        assert ev == pc == bo == {"skip": Q.SCALE_MISMATCH}
    else:
        assert Q.SCALE_MISMATCH not in (ev.get("skip"), pc.get("skip"), bo.get("skip"))


def test_printed_placebo_trade_equals_the_adjusted_one(world, tmp_path):
    P, info = world
    r, i = _rs(P, info)
    adj = Q.ep_placebo_trade(P, r, i, _mc(tmp_path / "a", P, "RS", i, _px(1.0)))
    prt = Q.ep_placebo_trade(P, r, i, _mc(tmp_path / "p", P, "RS", i, _px(0.1)))
    assert prt.get("skip") == adj.get("skip") and adj.get("skip") != Q.SCALE_MISMATCH
    if adj.get("skip") is None:
        assert prt["E"] == pytest.approx(adj["E"], rel=1e-9) and prt["r"] == pytest.approx(adj["r"], rel=1e-9)


def test_neg_missing_minutes_are_not_counted_in_the_basis(world, tmp_path):
    P, _info = world
    r, i = _filler(P)
    mc = Q.MinuteCache(tmp_path, lambda s, d: None)
    t = Q.new_basis_tally()
    assert Q.ep_placebo_trade(P, r, i, mc, tally=t) == {"skip": "no_minutes"}
    assert t == Q.new_basis_tally()


def test_neg_no_tally_counts_nothing_and_changes_nothing(world, tmp_path):
    P, info = world
    r, i = _rs(P, info)
    mc = _mc(tmp_path, P, "RS", i, _px(0.1))
    t = Q.new_basis_tally()
    assert Q.ep_placebo_trade(P, r, i, mc) == Q.ep_placebo_trade(P, r, i, mc, tally=t)


def test_analyze_carries_the_basis_counts_for_events_and_placebos(results):  # noqa: F811
    b = results["basis"]
    assert set(b) == {"breakout", "ep"}
    for fam in ("breakout", "ep"):
        for grp in ("events", "placebos", "controls"):
            assert set(b[fam][grp]) == set(Q.BASIS_KEYS)
        assert b[fam]["events"][Q.BASIS_AS_IS] > 0
        assert b[fam]["events"][Q.BASIS_REFUSED] == b[fam]["placebos"][Q.BASIS_REFUSED] == 0
    assert set(b["ep"]["fail_volume"]) == set(Q.BASIS_KEYS) | {"printed_rows"}
    assert "basis" not in Q.MEASURED_KEYS                        # the tab json is unchanged


def test_results_txt_prints_the_basis_counts(results):  # noqa: F811
    m = Q.measured(results, run_date="2026-12-14", window=results["window"], sha12="abcdef012345")
    txt = Q.results_txt(m, results)
    for grp in ("events", "placebos", "controls", "fail_volume"):
        assert f"basis (§14) {grp}: as-is" in txt
    assert "rescaled" in txt and "refused" in txt
    assert "Δ R " in txt and "Δ % net" in txt                   # the results keep R and % both


def test_neg_results_txt_without_basis_says_so():
    assert Q.basis_lines(None) == ["basis (§14): not in this results.json"]
    got = Q.basis_lines({"events": dict(Q.new_basis_tally(), rescaled=3, refused=2)})
    assert got == ["basis (§14) events: as-is 0 · rescaled 3 · refused 2 · no RTH bar 0"]


# ── 5. the frozen fail-volume rows: which were read on the printed basis ───────────────────────────────────────
def test_fail_volume_basis_lists_the_printed_rows(world, tmp_path):
    P, info = world
    r_rs, i = _rs(P, info)
    r_f = P.row_of("F00")

    def fn(sym, _day, f):
        return _px(0.1)(sym, _day, f) if sym == "RS" else (_px(3.0)(sym, _day, f) if sym == "F01" else f)
    mc = Q.MinuteCache(tmp_path, _Loader(P, fn))
    r_bad = P.row_of("F01")
    for s in ("RS", "F00", "F01"):
        mc.get(s, P.days[i])
    epx = {"fail_volume": [{"row": r_rs, "i": i, "day": P.days[i]}, {"row": r_f, "i": i, "day": P.days[i]},
                           {"row": r_bad, "i": i, "day": P.days[i]}]}
    got = Q.fail_volume_basis(P, mc, epx)
    assert got[Q.BASIS_RESCALED] == 1 and got[Q.BASIS_AS_IS] == 1 and got[Q.BASIS_REFUSED] == 1
    assert got["printed_rows"] == [{"symbol": "RS", "day": P.days[i]}]
    assert epx["fail_volume"][0] == {"row": r_rs, "i": i, "day": P.days[i]}    # nothing re-frozen / mutated


# ── 3. the tab: Δ on % net only; Δ R his call ──────────────────────────────────────────────────────────────────
def _fam_distinct():
    f = _fam("LEAD")
    f["delta"] = {"mean": 0.37, "ci_week": [0.31, 0.43], "ci_symbol": [0.29, 0.47]}
    f["delta_pct"] = {"mean": 0.55, "ci_week": [0.05, 0.95]}
    return f


def test_tab_serves_delta_in_pct_only_and_marks_delta_r_his_call():
    m = _measured()
    m["families"]["breakout"] = _fam_distinct()
    got = QT.measured_block(m)
    lines = got["verdict"]["breakout"]["lines"]
    vs = [x for x in lines if x.startswith("Against matched entries")]
    assert vs == ["Against matched entries with the same rules: +0.55% (by week +0.05 to +0.95); "
                  "Δ R: his call — not served."]
    blob = json.dumps(got, ensure_ascii=False)
    for n in ("0.37", "0.31", "0.43", "0.29", "0.47"):
        assert n not in blob
    assert QT.DELTA_R_NOT_SERVED == "Δ R: his call — not served"
    assert any("+0.12R a trade" in x for x in lines)               # R itself (not Δ) is still served


def test_neg_tab_delta_r_is_still_parsed_strictly():
    m = _measured()
    m["families"]["breakout"] = _fam_distinct()
    m["families"]["breakout"]["delta"].pop("mean")
    got = QT.measured_block(m)
    assert got["verdict"] is None and got["headline"] == QT.HEADLINE_NOT_AVAILABLE


def test_neg_too_small_family_serves_no_delta_line():
    m = _measured()
    m["families"]["ep"] = dict(_fam_distinct(), word="TOO_SMALL")
    lines = QT.measured_block(m)["verdict"]["ep"]["lines"]
    assert not any("Against matched" in x or "his call" in x for x in lines)


# ── 4. the measured json is not shipped: NOT MEASURED / pending his word ─────────────────────────────────────────
def test_measured_json_is_not_in_the_repo():
    assert not QT.MEASURED_FILE.exists()


def test_absent_json_renders_not_measured_pending_his_word(tab_world):  # noqa: F811
    assert not QT.MEASURED_FILE.exists()
    p = QT.served(now=NOW, db=tab_world)                                  # the real path, not monkeypatched
    assert p["status"] == "ready"
    assert p["headline"] == QT.HEADLINE_UNMEASURED and p["verdict"] is None
    assert p["lines"]["measured"] == [QT.NOT_MEASURED_LINE]
    assert "pending his word" in QT.NOT_MEASURED_LINE and "has not been run" not in QT.NOT_MEASURED_LINE
    blob = json.dumps(p, ensure_ascii=False)
    assert "R a trade" not in blob and "his call — not served" not in blob


def test_neg_a_present_json_is_served(tab_world, monkeypatch, tmp_path):  # noqa: F811
    f = tmp_path / "m.json"
    f.write_text(json.dumps(_measured()))
    monkeypatch.setattr(QT, "MEASURED_FILE", f)
    p = QT.served(now=NOW, db=tab_world)
    assert p["verdict"] is not None and p["lines"]["measured"] != [QT.NOT_MEASURED_LINE]
