"""Short-Term Cross study (spec st_cross rev 2, WP-2, 2026-12-30): studies/st_cross on a synthetic panel.

No real price is read, no network is reachable and nothing here is a result. `compare`, `panel_of` and `tree_case` are also
used by tests_ib/ in the study folder, which runs the insider study's originals beside the copies in the container.
"""
from __future__ import annotations

import ast
import gzip
import inspect
import json
import math
import os
import re
import shutil
import socket
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from short_term_cross import engine as E
from short_term_cross import vendor as V
from studies.st_cross import const as K
from studies.st_cross import controls as C
from studies.st_cross import events as EV
from studies.st_cross import outcomes as O
from studies.st_cross import report as REP
from studies.st_cross import run as R
from studies.st_cross import stats as S
from studies.st_cross import verdict as W

BACKEND = Path(__file__).resolve().parents[1]
STUDY = BACKEND / "studies" / "st_cross"
GOLDEN = Path(__file__).resolve().parent / "fixtures" / "st_cross_ib_golden_2026_12_30.json"
RESEARCH = Path("/Users/ajay/clinet-test/eod-audits/research")
SUNDAY = datetime(2026, 12, 27, 12, 0, tzinfo=R.ET)


@pytest.fixture(autouse=True)
def _no_socket(monkeypatch):
    def refuse(*_a, **_k):
        raise AssertionError("the study must not open a socket")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


# ── the numbers ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_frozen_choices_are_pinned():
    assert K.HORIZONS == (5, 10, 20) and (K.PRIMARY_ARM, K.PRIMARY_H) == ("full_pb", 10)
    assert (K.SPAN_START, K.SPLIT_ENTRY, K.LAST_ENTRY) == ("2017-04-03", "2022-01-21", "2026-11-17")
    assert (K.MATCH_RET_SD, K.MATCH_ADR_SD, K.BALANCE_MAX, K.MATCHED_MIN) == (0.20, 0.30, 0.10, 2 / 3)
    assert (K.RECENT_SESSIONS, K.BLOCK_HOLDS, K.PS_SHIFT, K.UNDER_BARS) == (20, 2, (21, 252), 252)
    assert K.ROBUST_ROWS == ("above", "ge20m", "no_fin", "vanish_m100")
    assert len(K.ARMS) * 3 == 39 and K.N_OTHER_CELLS == 74 == 38 + 12 * 3
    assert S.bonferroni_level(K.N_OTHER_CELLS) == pytest.approx(99.93, abs=0.005)


def _value(text, name):
    node = ast.parse(re.split(r"\s+#", text.strip())[0]).body[0]
    if isinstance(node.value, ast.Call):                              # frozenset({...})
        return set(ast.literal_eval(node.value.args[0]))
    if isinstance(node.value, ast.Tuple):
        return tuple(eval(compile(ast.Expression(e), "x", "eval"), {}) for e in node.value.elts)
    return ast.literal_eval(node.value)


@pytest.mark.parametrize("name", sorted(K.SOURCES))
def test_a_copied_number_equals_its_source_line(name):
    path, line, there = K.SOURCES[name]
    p = (RESEARCH if path[:4].isdigit() else BACKEND) / path
    if not p.exists():
        pytest.skip("the research folder is not on this machine")
    text = p.read_text(encoding="utf-8").splitlines()[line - 1]
    assert text.startswith(f"{there} ="), text
    mine = getattr(K, name)
    assert _value(text, there) == (set(mine) if name in ("TYPES", "BANK_SIC", "FUND_SIC") else mine)


def test_the_three_dates_against_the_panels_calendar():
    p = RESEARCH / "2026-12-16_insider_buys/cache/panel/sessions.json"
    if not p.exists():
        pytest.skip("the panel is not on this machine")
    days = json.loads(p.read_text())
    a, s, z = (days.index(d) for d in (K.SPAN_START, K.SPLIT_ENTRY, K.LAST_ENTRY))
    assert (s - a, z - s + 1) == (1210, 1211) and s == a + (z - a + 1) // 2
    assert z + max(K.HORIZONS) - 1 == len(days) - 1                   # the last 20-session hold ends on the last bar
    blocks = [np.unique(S.block_of(np.arange(s, z + 1), K.BLOCK_HOLDS * h, s)).size for h in K.HORIZONS]
    assert blocks == [122, 61, 31]


def test_the_insider_spread_is_the_one_in_its_results():
    p = RESEARCH / "2026-12-16_insider_buys/results.json"
    if not p.exists():
        pytest.skip("the insider study is not on this machine")
    for x in json.loads(p.read_text())["MEASURED"]["h1"]:
        if x["cell"] == "all" and x["split"] == "oos" and x["h"] in (5, 20):
            assert round(x["AN"]["date"]["se"] * math.sqrt(x["trades"]), 1) == K.INSIDER_SD[x["h"]]


def test_the_detectable_size_line():
    see = lambda n, h, lv: S.mde(n, K.INSIDER_SD[h], lv, k=V.N_CONTROLS)                         # noqa: E731
    lv = S.bonferroni_level(K.N_OTHER_CELLS)
    assert see(4458, 10, K.CI_PCT) == pytest.approx(0.93, abs=0.01)   # spec §3.7: "about 0.9%"
    assert see(4458, 5, lv) == pytest.approx(1.09, abs=0.01) and see(4458, 20, lv) == pytest.approx(1.82, abs=0.01)
    assert S.mde(1, 5, 95.0) is None
    assert W.sentence(W.NOT_SHOWN, "", 0.93) == "not shown; this test could only see about 0.9% or more"
    assert "no edge" not in W.sentence(W.NOT_SHOWN, "", None)


# ── the copies ──────────────────────────────────────────────────────────────────────────────────────────────────
def panel_of(x) -> dict:
    p = {k: np.array([[np.nan if v is None else v for v in r] for r in x[k]], dtype=np.float32) for k in ("o", "h", "l", "c")}
    p["sessions"] = [date.fromisoformat(d) for d in x["sessions"]]
    p["symbols"] = [f"N{i}" for i in range(p["c"].shape[0])]
    return p


def tree_case(bits, ns, third) -> dict:
    """One random input of the verdict rule; `third` = the name of the third clustering (issuer there, name here)."""
    up, dn, an_up, stress, trim, p2n, p2g, isn, isg, h0, h1, rob, flagged, gross_flip, no_int, few = (bool(b) for b in bits)

    def series(above, below):
        lo, hi = (0.5, 2.0) if above else ((-2.0, -0.5) if below else (-1.0, 1.0))
        return {k: {"lo": None if no_int and k == "block" else lo, "hi": None if no_int and k == "block" else hi}
                for k in ("date", "block", third)}
    n = [v + 100 for v in ns] if not few else ns
    return {"trades": n[0], third + "s": n[1], "dates": n[2], "blocks": n[3], "flagged_share": 0.2 if flagged and few else 0.01,
            "XN": series(up, dn), "XG": series(up and not (gross_flip and few), dn), "AN": series(an_up or not few, False),
            "stress_mean": 1.0 if stress or not few else -1.0, "xn_trim": 1.0 if trim or not few else -1.0,
            "placebo": {"beat_net": 0.99 if p2n or not few else 0.5, "beat_gross": 0.99 if p2g or up else 0.5},
            "is_xn": 1.0 if isn else -1.0, "is_xg": 1.0 if isg or isn else -1.0,
            "halves_xn": [1.0 if h0 or not few else -1.0, 1.0 if h1 or not few else None],
            "robust": {"pass": rob or isn}}


def close(a, b, tol=1e-9):
    if a is None or b is None:
        return a is b
    return a == b if isinstance(a, (bool, str)) else a == pytest.approx(b, rel=tol, abs=tol)


def last_print(c):
    fin = np.isfinite(c)
    return np.where(fin.any(axis=1), c.shape[1] - 1 - np.argmax(fin[:, ::-1], axis=1), -1)


def compare(x, want):
    p, sp = panel_of(x), {int(i): v for i, v in x["splits"].items()}
    mine = [O.hold(p, i, j, h, sp.get(i), K.RULES) for i, j, h in x["rows"]]
    assert len(mine) >= 500
    for a, b in zip(mine, want["hold"]):
        assert a["status"] == b["status"] and all(close(a[k], b[k]) for k in b), (a, b)
    table, seen = O.SplitTable(p["sessions"], sp), 0
    for (i, j, h), b in zip(x["rows"], want["hold"]):                 # the arrays of a whole day against the original
        got = O.hold_day(p, [i], j, h, table, last_print(p["c"]), K.RULES)
        assert bool(got["ok"][0]) == (b["status"] == "ok")
        if b["status"] != "ok":
            assert np.isnan(got["net"][0]) and not got["vanished"][0]
            continue
        seen += 1
        for mine_k, k in (("gross", "gross"), ("net", "net_x2u1"), ("stress", "net_stress"), ("bound_gross", "bound_gross"),
                          ("bound_net", "bound_net"), ("mae", "mae"), ("mfe", "mfe")):
            assert (np.isnan(got[mine_k][0]) and b[k] is None) or close(float(got[mine_k][0]), b[k]), (i, j, h, k)
        for k in ("glitch", "unsplit_watch", "vanished", "early_exit", "touch10"):
            assert bool(got[k][0]) == b[k], (i, j, h, k)
    assert seen >= 500
    d = p["sessions"]
    assert all(close(O.split_factor(sp.get(i), d[0], d[j]), w) for (i, j, _), w in zip(x["rows"], want["split_factor"]))
    levels = (95.0, S.bonferroni_level(74))
    kw = {"draws": 1200, "seed": 11, "chunk": K.BOOT_CHUNK, "min_clusters": V.MIN_CLUSTERS}
    got = [S.boot(x["values"], x[c], lv, **kw) for c in ("clusters", "few") for lv in levels]
    for a, b in zip(got, want["boot"]):
        assert all(close(a[k], b[k]) for k in b), (a, b)
    assert all(close(S.trim_mean(x["values"][:n], K.TRIM_FRAC), w) for n, w in zip((1, 2, 50, 149, 240), want["trim_mean"]))
    assert all(close(S.bonferroni_level(n), w) for n, w in zip((1, 36, 74), want["level"]))
    assert all(close(S.z_two_sided(v), w) for v, w in zip((95.0, 99.0, S.bonferroni_level(74)), want["z"]))
    assert all(close(S.mde(n, 20.3, 95.0, k=5), w) for n, w in zip((1, 30, 4458), want["mde"]))
    for h, kept, skipped in zip((1, 5, 10, 20), want["thin"], want["thin_skipped"]):
        keep, n = S.thin(x["thin_j"], x["thin_name"], h)
        assert sorted([m, j] for m, j, k in zip(x["thin_name"], x["thin_j"], keep) if k) == [list(k) for k in kept] and n == skipped
    assert [S.name_half(s) for s in ("AAPL", "NVDA", "ZZTA", "BRK.B")] == want["name_half"]
    assert S.block_of(list(range(1272, 1400, 7)), 20, 1272).tolist() == want["block_later"]
    assert S.block_of(list(range(62, 1272, 97)), 20, 62).tolist() == want["block_earlier"]
    n = len(x["p2_lo"])
    got = S.p2_beat(x["p2_lo"], [10] * n, x["p2_an"], x["p2_gross"], np.array(x["pool_net"]), np.array(x["pool_gross"]), sets=300, seed=5)
    assert got == want["p2"]
    words = {"NULL": W.NOT_SHOWN, "separates": W.LEAD, "EDGE": W.EDGE, "INVERTED": W.INVERTED, "too_small": W.TOO_SMALL, None: None}
    for bits, ns, w in zip(x["tree"], x["tree_n"], want["verdict"]):
        b = tree_case(bits, ns, "name")
        got = W.word(b, balance_fails=[], robust=b["robust"], placebo=b["placebo"], earlier={"XN": b["is_xn"], "XG": b["is_xg"]},
                     limits=R.limits())
        assert got[0] == words[w], (b, got, w)


def test_the_copies_answer_as_the_insider_study_did():
    doc = json.loads(GOLDEN.read_text(encoding="utf-8"))
    compare(doc["inputs"], doc["answers"])
    assert {"EDGE", "separates", "NULL", "INVERTED", "too_small", None} == set(doc["answers"]["verdict"])
    held = [r for r in doc["answers"]["hold"] if r["status"] == "ok"]
    assert all(sum(bool(r[k]) for r in held) >= 10 for k in ("glitch", "unsplit_watch", "vanished", "early_exit", "touch10"))


def test_a_whole_day_at_once_is_the_same_as_one_name_at_a_time():
    doc = json.loads(GOLDEN.read_text(encoding="utf-8"))["inputs"]
    p, sp = panel_of(doc), {int(i): v for i, v in doc["splits"].items()}
    table, n = O.SplitTable(p["sessions"], sp), p["c"].shape[0]
    for j in range(0, len(p["sessions"]), 3):
        for h in K.HORIZONS:
            day = O.hold_day(p, np.arange(n), j, h, table, last_print(p["c"]), K.RULES)
            for i in range(n):
                one = O.hold(p, i, j, h, sp.get(i), K.RULES)
                assert bool(day["ok"][i]) == (one["status"] == "ok")
                if day["ok"][i]:
                    assert close(float(day["net"][i]), one["net_x2u1"]) and bool(day["glitch"][i]) == one["glitch"]


def test_several_columns_at_once_equal_one_boot_each():
    rng = np.random.default_rng(3)
    a, b, cl = rng.normal(0, 1, 400), rng.normal(1, 2, 400), rng.integers(0, 60, 400)
    kw = {"draws": 700, "seed": 4, "chunk": 500, "min_clusters": 20}
    assert S.boot_many([a, b], cl, 95.0, **kw) == [S.boot(a, cl, 95.0, **kw), S.boot(b, cl, 95.0, **kw)]


def test_holds_level_and_robust_list_have_no_default():
    empty = inspect.Parameter.empty
    for fn, names in ((R.cells, ("horizons", "level_primary", "level_others", "robust", "primary", "arms")),
                      (R.family_b, ("horizons", "level", "split_rows", "between")), (R.side_rows, ("horizons",)),
                      (S.stat_block, ("level",)), (S.robust_rows, ("rows",)), (S.difference, ("level",)), (S.boot, ("level",)),
                      (R.outcome_tables, ("horizons",))):
        p = inspect.signature(fn).parameters
        assert all(p[n].default is empty for n in names), fn
    with pytest.raises(TypeError):
        S.boot([1.0], [1], 95.0)                                      # draws, seed, chunk and the cluster floor too


# ── a synthetic world: the insider cache's folders, 240 names on the study's own span ────────────────────────────
N_NAMES = 240
FILED, UNFILED, GONE, ADR, NO_SIC, BANK, SHELL = "S001", "S002", "S003", "S004", "S005", "S006", "S007"


def weekdays():
    d, out = date(2017, 1, 3), []
    while d <= date(2026, 12, 15):
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def write_world(root, days, bars, symbols, splits, sic, types):
    (root / "panel").mkdir(parents=True)
    for k, a in bars.items():
        np.save(root / "panel" / f"{k}.npy", a.astype(np.float32))
    (root / "panel" / "symbols.json").write_text(json.dumps(symbols))
    (root / "panel" / "sessions.json").write_text(json.dumps([d.isoformat() for d in days]))
    for d in ("types", "sic"):
        (root / "massive" / d).mkdir(parents=True)
    for day in ("2017-04-03", "2022-01-03"):
        with gzip.open(root / "massive" / "types" / f"{day}.json.gz", "wt") as fh:
            json.dump({s: {"type": t} for s, t in types.items()}, fh)
    with gzip.open(root / "massive" / "splits.json.gz", "wt") as fh:
        json.dump({"splits": splits}, fh)
    for s, code in sic.items():
        (root / "massive" / "sic" / f"{s}.json").write_text(json.dumps({"sic": code}))


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    root = tmp_path_factory.mktemp("stx") / "cache"
    days, rng = weekdays(), np.random.default_rng(20261230)
    n = len(days)
    symbols = [f"S{i:03d}" for i in range(N_NAMES)] + ["QQQ", "ETF1"]
    M = len(symbols)
    c = np.exp(np.cumsum(rng.normal(0.0002, 0.016, (M, n)), axis=1)) * rng.uniform(40, 90, M)[:, None]
    c = 30 + 0.5 * c                                                  # stays far over $1
    o = c * np.exp(rng.normal(0, 0.006, c.shape))
    h, lo = np.maximum(o, c) * np.exp(np.abs(rng.normal(0, 0.006, c.shape))), np.minimum(o, c) * np.exp(-np.abs(rng.normal(0, 0.006, c.shape)))
    v = rng.lognormal(math.log(33e6), 0.35, c.shape) / c              # about $25M to $45M a day: one tier, over $20M
    bars = dict(o=o, h=h, l=lo, c=c, v=v)
    at = {s: i for i, s in enumerate(symbols)}
    t = days.index(date(2023, 6, 1))
    for k in "ohlc":
        bars[k][at[FILED], t:] /= 10                                  # 10-for-1, on file
        bars[k][at[UNFILED], t:] *= 6                                 # a jump nobody filed
    bars["v"][at[FILED], t:] *= 10
    bars["v"][at[UNFILED], t:] /= 6
    for k in "ohlcv":
        bars[k][at[GONE], days.index(date(2024, 5, 1)):] = np.nan     # stops printing
    codes = ("2834", "7372", "3674", "1311")
    sic = {s: codes[i % 4] for i, s in enumerate(symbols[:N_NAMES])}
    sic.update({NO_SIC: None, BANK: "6022", SHELL: "6770"})
    types = {s: "CS" for s in symbols[:N_NAMES]}
    types.update({ADR: "ADRC", "QQQ": "ETF", "ETF1": "ETF"})
    splits = {FILED: [{"execution_date": days[t].isoformat(), "split_from": 1, "split_to": 10}]}
    write_world(root, days, bars, symbols, splits, sic, types)
    groups = {s: ("shell" if x == "6770" else x[:2]) for s, x in sic.items() if x}
    gp = root.parent / "groups.json"
    gp.write_text(json.dumps(groups))
    return SimpleNamespace(root=root, groups=gp, days=days, bars=bars, symbols=symbols, at=at, splits=splits, sic=sic, types=types)


@pytest.fixture(scope="module")
def study(world):
    """Signals, controls and outcomes of the synthetic world, with few draws."""
    mp = pytest.MonkeyPatch()
    mp.setattr(R, "PKG", world.root.parent)
    bk = EV.build(EV.Inputs(world.root, world.groups))
    cuts = json.loads(json.dumps(EV.cutpoints(bk)))
    mem = EV.members(bk, cuts)
    sig = EV.signals(bk, mem)
    ctrl = C.match_all(bk, sig, cuts, rows_of=R.match_rows)
    out = R.outcome_tables(world.root, bk, K.HORIZONS)
    mp.undo()
    return SimpleNamespace(bk=bk, cuts=cuts, mem=mem, sig=sig, ctrl=ctrl, out=out)


def context(study, out=None):
    cx = S.Context(study.bk, study.sig, study.ctrl, study.mem, study.cuts, out or study.out, draws=400, sets=60, seed=K.SEED)
    cx.year_of = np.array([d.year for d in weekdays()])
    return cx


def planted(study, arm, h, gain):
    """The outcome tables with `gain` percent added to every signal row of one arm."""
    t = {k: v.copy() for k, v in study.out[h].items()}
    rows = study.sig[arm]["row"]
    for f in ("gross", "net", "stress", "bound_gross", "bound_net"):
        t[f][rows] += gain
    return {**study.out, h: t}


def one_cell(cx, arm, h, primary=True):
    return R.cells(cx, arms=(arm,), horizons=(h,), primary=(arm, h) if primary else None, level_primary=95.0,
                   level_others=S.bonferroni_level(74), robust=K.ROBUST_ROWS)[0]


# ── events ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_synthetic_world_exercises_every_arm(study):
    bk = study.bk
    assert SHELL not in bk.symbols and "QQQ" not in bk.symbols and bk.funnel["names_shell"] == 1
    assert all(study.sig[a]["row"].size for a in K.ARMS) and len(bk.facts) > 5000
    assert bk.funnel["restart_jump"] == 1
    assert set(np.unique(study.mem["rs_sector"])) == {-1, 0, 1}


def test_every_pool_row_and_signal_is_in_the_cohort_on_its_day(world, study):
    bk, p = study.bk, study.bk.pool
    assert np.all(np.diff(p["t"]) >= 0) and p["t"].min() >= bk.t0 and p["t"].max() == bk.t1 == bk.last - 1
    assert p["k"].min() >= E.MIN_BARS
    for a, s in study.sig.items():
        assert np.all(np.diff(s["row"]) >= 0) and s["row"].max() < p["t"].size
        assert np.all(bk.x["m"][s["cross"]] == p["m"][s["row"]])
        assert np.all(p["t"][s["row"]] - bk.x["t"][s["cross"]] >= (3 if a in ("pb", "full_pb") else 0))


def test_the_facts_are_the_engines_on_the_bars_up_to_that_day(world, study):
    """One name, every cross: cut the panel after the cross day and ask the engine again."""
    bk, inp = study.bk, EV.Inputs(world.root, world.groups)
    m = bk.symbols.index("S010")
    nm = EV.Name(inp, int(bk.names[m]))
    ids = np.flatnonzero(bk.x["m"] == m)
    assert ids.size > 10
    for i in ids.tolist():
        k = int(np.searchsorted(nm.q, bk.x["t"][i]))
        c = nm.c[:k + 1]
        slow = int(bk.x["slow"][i])
        s = E.series(c)
        assert k in E.up_crosses(s, slow)
        f = E.facts(s, c, k, slow)
        assert f["spread_pct"] == pytest.approx(bk.facts[i]["spread_pct"], rel=1e-9)
        assert f["both_rising"] == bk.facts[i]["both_rising"] and f["macd_state"] == bk.facts[i]["macd_state"]


def test_the_short_slice_reads_the_same_pullback_as_the_whole_run(world, study):
    inp, bk, seen = EV.Inputs(world.root, world.groups), study.bk, 0
    for m in range(8, 40):
        nm = EV.Name(inp, int(bk.names[m]))
        s = E.series(nm.c)
        b = [nm.o, nm.h, nm.l, nm.c, nm.v]
        for u in E.up_crosses(s, 30):
            got = EV.pullbacks(b, s, 30, u)
            for v, need in K.PB_VARIANTS.items():
                r = E.first_pullback(*b, s, 30, u, s["n"] - 1, need=need)
                assert got[v][0] == r["state"], (m, u, v)
                assert got[v][1] == (r["i"] if r["state"] == "signal" else None) and got[v][2] == r["touch_i"]
                seen += r["state"] == "signal"
            if got["pb_first_touch"][0] == "signal":
                assert got["pb_first_touch"][1:] == got["pb"][1:]
    assert seen > 100


def test_the_loose_rule_by_hand():
    n = 80
    c = np.full(n, 100.0)
    ef = [99.0] * n
    o, h, lo, v = c - 0.5, c + 1.0, c - 0.5, np.full(n, 1e6)
    h[60] = 102.0
    v[59:] = 5e5
    assert EV.loose_pullback(o, h, lo, c, v, ef, 60, 70) == 61        # its low is within 1% of the line, its close 2% under
    o[61] = 101.0
    assert EV.loose_pullback(o, h, lo, c, v, ef, 60, 70) is None      # a red first touch settles it, later bars do not count
    assert EV.loose_pullback(o, h, lo + 5, c, v, ef, 60, 70) is None


def rebuild(world, tmp_path, *, splits=None, bars=None):
    root = tmp_path / "cache"
    write_world(root, world.days, bars or world.bars, world.symbols, splits or world.splits, world.sic, world.types)
    return EV.build(EV.Inputs(root, world.groups), stride=8)


def book_rows(bk):
    x = bk.x
    return [(bk.symbols[m], int(t), int(s), f["spread_pct"], f["slope"][9], f["vs_qqq"], st)
            for m, t, s, f, st in zip(x["m"], x["t"], x["slow"], bk.facts, bk.states)]


def same_rows(a, b):
    assert len(a) == len(b) > 100
    for x, y in zip(a, b):
        assert x[:3] == y[:3] and x[3:6] == pytest.approx(y[3:6], rel=1e-6, abs=1e-6) and x[6] == y[6]


def test_NEGATIVE_a_future_split_or_a_rewritten_future_changes_no_earlier_event(world, tmp_path):
    names = EV.build(EV.Inputs(world.root, world.groups), stride=8)
    base = book_rows(names)
    late = [{"execution_date": "2026-12-01", "split_from": 1, "split_to": 4}]
    bars = {k: v.copy() for k, v in world.bars.items()}
    cut = world.days.index(date(2026, 12, 1))
    for s in names.symbols:                                           # the split prints: prices / 4, shares × 4
        for k in "ohlc":
            bars[k][world.at[s], cut:] /= 4
        bars["v"][world.at[s], cut:] *= 4
    splits = {**world.splits, **{s: world.splits.get(s, []) + late for s in names.symbols}}
    same_rows(book_rows(rebuild(world, tmp_path / "a", splits=splits, bars=bars)), base)
    t = world.days.index(date(2025, 3, 3))
    junk = {k: v.copy() for k, v in world.bars.items()}
    rng = np.random.default_rng(1)
    for k in "ohlcv":
        junk[k][:, t + 1:] *= np.exp(rng.normal(0, 0.3, junk[k][:, t + 1:].shape))
    got = [r[:6] for r in book_rows(rebuild(world, tmp_path / "b", bars=junk)) if r[1] <= t]
    assert [g[:3] for g in got] == [r[:3] for r in base if r[1] <= t]
    assert all(g[3:6] == pytest.approx(r[3:6], rel=1e-6, abs=1e-6) for g, r in zip(got, [r for r in base if r[1] <= t]))


def test_NEGATIVE_an_unfiled_jump_gives_no_signal_for_60_bars_and_a_filed_split_does(world, study):
    bk, t = study.bk, world.days.index(date(2023, 6, 1))
    m = bk.symbols.index(UNFILED)
    ks = bk.pool["t"][bk.pool["m"] == m]
    assert not np.any((ks >= t) & (ks < t + E.MIN_BARS)) and np.any(ks >= t + E.MIN_BARS) and np.any(ks < t)
    ks = bk.pool["t"][bk.pool["m"] == bk.symbols.index(FILED)]
    assert np.all(np.isin(np.arange(t - 5, t + 60), ks))


# ── cut points ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_the_cut_points_read_no_later_half_row(study):
    bk = study.bk
    later = bk.x["t"] + 1 >= bk.split
    fake = SimpleNamespace(x=bk.x, split=bk.split, pool={k: v.copy() for k, v in bk.pool.items()}, side=list(bk.side),
                           facts=[dict(f, slope={9: 99.0}, spread_pct=0.0) if late else f for f, late in zip(bk.facts, later)])
    for k in ("px", "lr20", "ladr", "lr5"):
        fake.pool[k][bk.pool["t"] + 1 >= bk.split] = 7.0
    fake.side = [dict(s, slope_slow=99.0) if late else s for s, late in zip(bk.side, later)]
    assert EV.cutpoints(fake) == EV.cutpoints(bk)
    first = int(np.flatnonzero(~later & (bk.x["slow"] == 30))[0])
    fake.facts = list(bk.facts)
    fake.facts[first] = dict(bk.facts[first], slope={9: 99.0})
    assert later.any() and EV.cutpoints(fake)["x930"] != {} and EV.cutpoints(bk)["split_entry"] == K.SPLIT_ENTRY


def test_the_cuts_are_the_thirds_of_the_earlier_plain_crosses(study):
    bk = study.bk
    f = [f for f, t in zip(bk.facts, bk.x["t"]) if f["pair"] == "x930" and t + 1 < bk.split]
    c = study.cuts["x930"]
    assert np.mean([x["slope"][9] >= c["slope_min"] for x in f]) == pytest.approx(1 / 3, abs=0.01)
    assert np.mean([x["spread_pct"] <= c["spread_max"] for x in f]) == pytest.approx(1 / 3, abs=0.01)
    assert set(study.cuts["x921"]) == {"slope_min", "spread_max"}


# ── controls ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_a_control_is_never_the_name_a_recent_cross_or_a_recent_signal(study):
    bk, p = study.bk, study.bk.pool
    for arm in ("x930", "x921", "pb", "full_pb"):
        rows, tab = study.sig[arm]["row"], study.ctrl[arm]["main"]
        i, k = np.nonzero(tab >= 0)
        assert i.size > 50
        r, c = rows[i], tab[i, k]
        assert np.all(p["t"][r] == p["t"][c]) and np.all(p["m"][r] != p["m"][c]) and np.all(p["tier"][r] == p["tier"][c])
        sd = study.cuts["match_sd"]
        assert np.abs(p["lr20"][r] - p["lr20"][c]).max() <= 0.20 * sd["lr20"] + 1e-6
        assert np.abs(p["ladr"][r] - p["ladr"][c]).max() <= 0.30 * sd["ladr"] + 1e-6
        slow = E.PAIRS.get(arm, 30)
        day_of = {}
        for q in rows.tolist():
            day_of.setdefault(int(p["m"][q]), []).append(int(p["t"][q]))
        for q in c[::7].tolist():
            m, t = int(p["m"][q]), int(p["t"][q])
            assert not bk.up[slow][m, t - 19:t + 1].any()
            assert not any(t - 19 <= d <= t for d in day_of.get(m, []))


def day(n=8, **over):
    d = {"m": np.arange(n), "tier": np.ones(n, int), "lr20": np.zeros(n), "lr5": np.zeros(n), "ladr": np.zeros(n), "lnpx": np.zeros(n),
         "band": np.zeros(n, int), "bin": np.zeros(n, int), "grp": np.zeros(n, int), "above30": np.ones(n, bool),
         "above21": np.ones(n, bool), "ge20m": np.ones(n, bool), "fin": np.zeros(n, bool)}
    d.update({k: np.asarray(v).astype(d[k].dtype) for k, v in over.items()})
    return d


SD = {"lr20": 1.0, "ladr": 1.0, "lnpx": 1.0, "lr5": 1.0}


def test_the_match_by_hand():
    ok = np.ones(8, bool)
    pick = lambda d, row="main", ok=ok: C.pick(d, 0, ok, SD, row, 30).tolist()                   # noqa: E731
    assert pick(day()) == [1, 2, 3, 4, 5]                             # ties by name, five at most, never itself
    assert pick(day(lr20=[0, .3, .1, .2, .21, 9, 9, 9])) == [2, 3]    # 0.20 SD is in, 0.21 is out
    assert pick(day(ladr=[0, .31, .3, 9, 9, 9, 9, 9])) == [2]
    assert pick(day(lnpx=[0, 5, 4, 3, 2, 1, .5, .1])) == [7, 6, 5, 4, 3]
    assert pick(day(tier=[1, 2, 2, 2, 2, 2, 2, 1])) == [7]
    assert pick(day(), ok=np.array([1, 0, 0, 1, 0, 0, 0, 0], bool)) == [3]
    assert pick(day(above30=[1, 0, 1, 0, 0, 0, 0, 0]), "above") == [2]
    assert pick(day(ge20m=[1, 0, 1, 0, 0, 0, 0, 0]), "ge20m") == [2] and pick(day(fin=[0, 1, 0, 1, 1, 1, 1, 1]), "no_fin") == [2]
    assert pick(day(grp=[3, 3, 4, 4, 4, 4, 4, 4]), "match_ind") == [1] and pick(day(grp=[-1] * 8), "match_ind") == []
    assert pick(day(lr5=[0, .2, .3, 9, 9, 9, 9, 9]), "match5") == [1]
    assert pick(day(lr20=[9, 0, 8, 0, 0, 0, 0, 0], bin=[9, 0, 9, 0, 0, 0, 0, 0]), "match_bin") == [2]


def test_NEGATIVE_no_twin_and_an_unknown_value_give_no_control():
    ok = np.ones(8, bool)
    assert C.pick(day(lr20=[5] + [0] * 7), 0, ok, SD, "main").size == 0
    assert C.pick(day(lr20=[np.nan] + [0] * 7), 0, ok, SD, "main").size == 0
    assert C.pick(day(ladr=[0] + [np.nan] * 7), 0, ok, SD, "main").size == 0


def test_NEGATIVE_an_unmatched_trade_is_never_a_zero(study):
    cx = context(study)
    r = study.sig["x930"]["row"][-400:]
    tab = C.lookup(cx.sig, cx.ctrl, "x930")[-400:].copy()
    tab[::2] = -1
    T = S.trades(cx, r, tab, 10)["later"]
    lone = (T["ctrl"] < 0).all(axis=1)
    assert lone.any() and np.isnan(T["XN"][lone]).all() and np.isnan(T["XN_bound"][lone]).all()
    b = S.stat_block(cx, T, 95.0)
    assert b["matched"] == int((~lone).sum()) < b["trades"] and b["XN"]["date"]["n"] == b["matched"]
    assert b["XN"]["date"]["mean"] == pytest.approx(T["XN"][~lone].mean())


def test_the_control_table_of_a_filtered_arm_is_its_crosses_own(study):
    a, base = study.sig["fast"], study.sig["x930"]
    tab = C.lookup(study.sig, study.ctrl, "fast")
    for i in range(0, a["row"].size, 97):
        k = int(np.flatnonzero(base["cross"] == a["cross"][i])[0])
        assert base["row"][k] == a["row"][i] and np.array_equal(tab[i], study.ctrl["x930"]["main"][k])


# ── balance ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_balance_gate_by_hand():
    good = {"std_diff": {k: 0.02 for k in C.SHOWN}, "matched_share": 0.8}
    assert C.balance_fails(good) == []
    for k in C.GATED:
        assert C.balance_fails({**good, "std_diff": {**good["std_diff"], k: -0.101}})
        assert C.balance_fails({**good, "std_diff": {**good["std_diff"], k: None}})
        assert not C.balance_fails({**good, "std_diff": {**good["std_diff"], k: 0.1}})
    assert not C.balance_fails({**good, "std_diff": {**good["std_diff"], "ret5": 0.9, "slope9": 0.9}})
    assert C.balance_fails({**good, "matched_share": 0.66}) and not C.balance_fails({**good, "matched_share": 2 / 3})
    assert C.std_diff(np.array([1.0, 3.0]), np.array([0.0, 2.0])) == pytest.approx(1.0)
    assert C.std_diff(np.array([1.0]), np.array([np.nan])) is None and C.std_diff(np.ones(2), np.zeros(2)) == math.inf


def test_the_balance_table_reads_each_trade_against_its_own_controls(study):
    p, r = study.bk.pool, study.sig["x930"]["row"]
    b = C.balance(p, r, study.ctrl["x930"]["main"])
    assert b["trades"] == r.size and 0 < b["matched"] < r.size and set(b["std_diff"]) == set(C.SHOWN)
    same = C.balance(p, r, np.repeat(r[:, None], 5, axis=1))
    assert all(abs(v) < 1e-6 for v in same["std_diff"].values()) and same["industry_gap"] == pytest.approx(0, abs=1e-9)
    none = C.balance(p, r[:5], np.full((5, 5), -1))
    assert none["matched"] == 0 and len(C.balance_fails(none)) == 5


# ── outcomes ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_a_name_that_stops_printing_leaves_at_its_last_close_and_at_minus_100_in_the_robust_row(world, study):
    bk, last = study.bk, world.days.index(date(2024, 5, 1)) - 1
    m, i = bk.symbols.index(GONE), world.at[GONE]
    r = int(np.flatnonzero((bk.pool["m"] == m) & (bk.pool["t"] == last - 4))[0])          # entry 4 sessions before the end
    o = study.out[10]
    entry, end = np.float32(world.bars["o"][i, last - 3]), np.float32(world.bars["c"][i, last])
    assert o["vanished"][r] and o["early_exit"][r] and o["ok"][r]
    assert o["gross"][r] == pytest.approx(100 * (float(end) / float(entry) - 1), rel=1e-4)
    assert o["bound_gross"][r] == -100 and o["bound_net"][r] < -100 and not study.out[5]["vanished"][r - 0] is None
    cx = context(study)
    T = S.trades(cx, [r], [[-1] * 5], 10)["later"]
    T.update({"XN": np.array([1.0]), "XN_bound": np.array([-100.0]), "XG_bound": np.array([-100.0]), "XG": np.array([1.0])})
    row = S.robust_rows(cx, {"vanish_m100": T}, ("vanish_m100",))
    assert row["rows"]["vanish_m100"]["XN"]["mean"] == -100.0 and not row["pass"]
    last_day = int(np.flatnonzero((bk.pool["m"] == m) & (bk.pool["t"] == last))[0])        # no open after the last close
    assert not o["ok"][last_day] and np.isnan(o["net"][last_day])


def test_NEGATIVE_a_crash_that_then_stops_printing_is_at_minus_100_in_the_robust_row(world, study, tmp_path, monkeypatch):
    """verify M2: down 85% in a day, then no print = a flagged jump AND vanished. Out of the main row, in `vanish_m100`, for a
    trade and for a control; a flagged name that goes on printing stays out of both."""
    bk, p, calm = study.bk, study.bk.pool, context(study)
    T = R._table(calm, "x930", 10)["later"]
    full = np.flatnonzero((T["ctrl"] >= 0).sum(axis=1) >= 2)
    a = int(T["row"][full[0]])                                        # its own name will crash
    far = [i for i in full.tolist() if T["j"][i] > T["j"][full[0]] + 60 and p["m"][a] not in (T["m"][i], *p["m"][T["ctrl"][i]])]
    b, ctrl = int(T["row"][far[0]]), int(T["ctrl"][far[0]][0])        # here the first control will
    bars = {k: v.copy() for k, v in world.bars.items()}
    for r in (a, ctrl):
        i, day_ = int(bk.names[p["m"][r]]), int(p["t"][r]) + 3        # the third session of the hold
        for k in "ohlc":
            bars[k][i, day_] *= 0.15
        for k in "ohlcv":
            bars[k][i, day_ + 1:] = np.nan
    write_world(tmp_path / "cache", world.days, bars, world.symbols, world.splits, world.sic, world.types)
    monkeypatch.setattr(R, "PKG", world.root.parent)
    out = R.outcome_tables(tmp_path / "cache", bk, (10,))
    o, cx = out[10], context(study, out)
    for r in (a, ctrl):
        assert o["vanished"][r] and o["glitch"][r] and o["ok"][r] and not cx.usable(10)[r] and cx.usable(10, gone=True)[r]
    main, gone = R._table(cx, "x930", 10)["later"], R._robust_tables(cx, "x930", 10, K.ROBUST_ROWS)["vanish_m100"]
    assert a not in main["row"] and a in gone["row"] and gone["flagged"] < main["flagged"]
    i = int(np.flatnonzero(gone["row"] == a)[0])
    twins = gone["ctrl"][i][gone["ctrl"][i] >= 0]
    assert o["bound_gross"][a] == -100 and gone["XG_bound"][i] == pytest.approx(-100 - o["bound_gross"][twins].mean(), abs=1e-3)
    i, k = int(np.flatnonzero(main["row"] == b)[0]), int(np.flatnonzero(gone["row"] == b)[0])
    assert ctrl not in main["ctrl"][i] and ctrl in gone["ctrl"][k]
    twins = gone["ctrl"][k][gone["ctrl"][k] >= 0]
    assert gone["XG_bound"][k] == pytest.approx(o["bound_gross"][b] - o["bound_gross"][twins].mean(), abs=1e-3)
    assert gone["XG_bound"][k] > main["XG_bound"][i] + 10             # a control at -100 helps the trade, and is counted
    row = one_cell(cx, "x930", 10)["robust"]["rows"]["vanish_m100"]
    assert row["n"] == int(np.isfinite(gone["XN_bound"]).sum()) and row["XN"]["mean"] == pytest.approx(np.nanmean(gone["XN_bound"]))
    t = world.days.index(date(2023, 6, 1))                            # an unfiled jump, still printing: out either way
    r = int(np.flatnonzero((p["m"] == bk.symbols.index(UNFILED)) & (p["t"] == t - 3))[0])
    for keep in (False, True):
        x = S.trades(calm, [r], [[-1] * 5], 5, gone=keep)["later"]
        assert x["j"].size == 0 and x["flagged"] == 1


def test_a_filed_split_in_the_hold_makes_no_return(world, study):
    bk, t, i = study.bk, world.days.index(date(2023, 6, 1)), world.at[FILED]
    r = int(np.flatnonzero((bk.pool["m"] == bk.symbols.index(FILED)) & (bk.pool["t"] == t - 3))[0])
    o = study.out[5]
    want = 100 * (10 * world.bars["c"][i, t + 2] / world.bars["o"][i, t - 2] - 1)
    assert o["gross"][r] == pytest.approx(want, rel=1e-3) and not o["glitch"][r]
    r = int(np.flatnonzero((bk.pool["m"] == bk.symbols.index(UNFILED)) & (bk.pool["t"] == t - 3))[0])
    assert o["glitch"][r] and not context(study).usable(5)[r]


# ── trades, thinning, blocks ─────────────────────────────────────────────────────────────────────────────────────
def test_one_open_trade_per_name_and_both_halves_apart(study):
    cx = context(study)
    for h in K.HORIZONS:
        T = R._table(cx, "x930", h)
        for half, t in T.items():
            for m in np.unique(t["m"])[:40]:
                assert np.all(np.diff(np.sort(t["j"][t["m"] == m])) >= h)
            assert t["signals"] == t["no_entry"] + t["flagged"] + t["overlap_skipped"] + t["j"].size
        assert T["earlier"]["j"].max() < cx.bk.split <= T["later"]["j"].min()
    assert S.thin([5, 5, 14, 15], [1, 1, 1, 1], 10)[0].tolist() == [True, False, False, True]


def test_blocks_are_two_holds_wide(study):
    cx = context(study)
    for h in K.HORIZONS:
        t = R._table(cx, "x930", h)["later"]
        b = S.clusters(cx, t, "block")
        assert np.array_equal(b, (t["j"] - cx.bk.split) // (2 * h))


def test_filter_first_then_thin(study):
    cx = context(study)
    rows = cx.sig["x930"]["row"]
    mask = np.zeros(rows.size, bool)
    m = cx.pool["m"][rows]
    a = next(int(q) for q in np.unique(m) if S.thin(cx.pool["t"][rows[m == q]], m[m == q], 20)[1] > 0)
    at = np.flatnonzero(m == a)
    keep, _ = S.thin(cx.pool["t"][rows[at]], m[at], 20)
    lost = at[~keep][0]
    mask[lost] = True                                                 # skipped in the plain arm, traded when it stands alone
    T = R._table(cx, "x930", 20, mask=mask)
    assert sum(t["j"].size for t in T.values()) == 1


# ── the words on planted data ────────────────────────────────────────────────────────────────────────────────────
def test_random_prices_are_not_shown(study):
    c = one_cell(context(study), "x930", 10)
    assert c["balance"]["no_word"] == [], c["balance"]
    assert c["word"] == W.NOT_SHOWN and "could only see about" in c["reads"]


def test_a_planted_gain_is_an_edge_and_a_planted_loss_is_inverted(study):
    c = one_cell(context(study, planted(study, "x930", 10, 4.0)), "x930", 10)
    assert c["word"] == W.EDGE, c["why"]
    assert c["later"]["XN"]["date"]["mean"] == pytest.approx(4.0, abs=1.0) and c["placebo"]["beat_net"] == 1.0
    c = one_cell(context(study, planted(study, "x930", 10, -4.0)), "x930", 10)
    assert c["word"] == W.INVERTED


def test_NEGATIVE_a_poor_match_withholds_the_word_from_a_planted_gain(study):
    cx = context(study, planted(study, "x930", 10, 4.0))
    keep = cx.ctrl
    p, rows = cx.pool, cx.sig["x930"]["row"]
    tab = keep["x930"]["main"].copy()                                 # controls swapped for the coldest name of that day
    for i, r in enumerate(rows.tolist()):
        a, z = int(cx.bk.day_at[p["t"][r]]), int(cx.bk.day_at[p["t"][r] + 1])
        tab[i, :] = -1
        tab[i, 0] = a + int(np.argmin(p["lr20"][a:z]))
    cx.ctrl = {**keep, "x930": {**keep["x930"], "main": tab}}
    c = one_cell(cx, "x930", 10)
    assert c["word"] is None and "ret20" in c["why"] and "no verdict word" in c["reads"]
    half = keep["x930"]["main"].copy()
    half[np.random.default_rng(0).random(rows.size) < 0.5] = -1
    cx.ctrl = {**keep, "x930": {**keep["x930"], "main": half}}
    c = one_cell(cx, "x930", 10)
    assert c["word"] is None and "two thirds" in c["why"]


def test_family_b_splits_the_same_thinned_trades(study):
    out = planted(study, "macd", 10, 4.0)
    got = {f["row"]: f for f in R.family_b(context(study, out), split_rows=("macd", "rs_sector"), between=(("pb", "x930"),),
                                           horizons=(10,), level=95.0)}
    f = got["macd: pass - fail inside x930"]
    cx = context(study, out)
    base = R._table(cx, "x930", 10)["later"]
    assert f["later"]["a"]["trades"] + f["later"]["b"]["trades"] == base["j"].size
    assert f["later"]["XN"]["diff"] == pytest.approx(4.0, abs=1.2)
    assert f["word"] in (W.ADDS, None) and (f["word"] == W.ADDS or "balance" in f["why"])
    s = got["rs_sector: pass - fail inside x930"]["later"]
    unknown = int((study.mem["rs_sector"] == -1).sum())
    assert unknown and s["a"]["trades"] + s["b"]["trades"] < base["j"].size                    # unknown is on neither side
    assert "pb - x930" in got


def family(lo, hi, earlier=1.0, n=100, dates=50):
    s = {"diff": (lo + hi) / 2, **{k: {"lo": lo, "hi": hi} for k in S.CLUSTERINGS}}
    side = {"trades": n, "matched": n, "dates": dates, "blocks": dates}
    return ({"a": side, "b": dict(side), "XN": s, "XG": s}, {"XN": {"diff": earlier}, "XG": {"diff": earlier}})


def test_the_family_b_words():
    word = lambda pair, fails=(): W.family_word(pair[0], balance_fails=list(fails), earlier=pair[1], limits=R.limits())[0]     # noqa: E731
    assert word(family(0.1, 1)) == W.ADDS and word(family(-1, -0.1)) == W.TAKES_AWAY and word(family(-1, 1)) == W.NOT_SHOWN
    assert word(family(0.1, 1, earlier=-0.1)) == W.NOT_SHOWN and word(family(0.1, 1, n=29)) == W.TOO_SMALL
    assert word(family(0.1, 1, dates=19)) == W.TOO_SMALL and word(family(0.1, 1), ["first: ret20"]) is None


def test_the_order_of_no_word_and_too_small():
    b = tree_case([1, 0] + [1] * 12 + [0, 0], [200] * 4, "name")
    say = lambda **kw: W.word({**b, **kw}, balance_fails=[], robust=b["robust"], placebo=b["placebo"],                         # noqa: E731
                              earlier={"XN": 1, "XG": 1}, limits=R.limits())[0]
    assert say() == W.EDGE and say(flagged_share=0.051) is None and say(flagged_share=0.05) == W.EDGE
    assert say(trades=29) == W.TOO_SMALL and say(names=29) == W.TOO_SMALL and say(blocks=19) == W.TOO_SMALL
    assert say(xn_trim=-1) == W.LEAD and say(halves_xn=[1, None]) == W.LEAD


# ── date shift ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_date_shift_only_goes_forward_and_never_wraps(study, monkeypatch):
    cx = context(study)
    T = R._table(cx, "x930", 5)["later"]
    seen = []

    class Watch(np.ndarray):
        def __getitem__(self, key):
            if isinstance(key, tuple) and len(key) == 2 and isinstance(key[1], np.ndarray):
                seen.append(np.asarray(key[1]))
            return np.asarray(super().__getitem__(key))
    cx._pos = cx.position().view(Watch)
    d = S.date_shift(cx, T)
    assert len(seen) == cx.sets
    top = max(int(s.max()) for s in seen if s.size)
    assert top <= cx.bk.t1 - cx.bk.t0                                 # never past the last signal session
    first = int(T["j"].min()) - 1 - cx.bk.t0
    assert min(int(s.min()) for s in seen if s.size) >= first + K.PS_SHIFT[0]
    assert 0 < d["dropped_share"] < 1 and d["trades"] == T["j"].size
    early = S.date_shift(context(study), R._table(cx, "x930", 5)["earlier"])
    assert 0 < early["dropped_share"] < 1


def test_NEGATIVE_the_date_shift_cannot_change_a_word(study, monkeypatch):
    want = one_cell(context(study), "x930", 10)
    monkeypatch.setattr(S, "date_shift", lambda *_a: 1 / 0)
    got = one_cell(context(study), "x930", 10)
    assert (got["word"], got["why"]) == (want["word"], want["why"])
    assert "date_shift" not in inspect.getsource(W) and "shift" not in inspect.signature(W.word).parameters


# ── the stages and the freeze ────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def desk(tmp_path, monkeypatch):
    """A small cache folder, an output folder and copies of the code, all free to change."""
    code = tmp_path / "backend"
    shutil.copytree(STUDY, code / "studies" / "st_cross", ignore=shutil.ignore_patterns("__pycache__"))
    (code / "short_term_cross").mkdir()
    for f in R.ENGINE_FILES:
        shutil.copy(BACKEND / "short_term_cross" / f, code / "short_term_cross" / f)
    monkeypatch.setattr(R, "HERE", code / "studies" / "st_cross")
    monkeypatch.setattr(R, "PKG", code / "short_term_cross")
    monkeypatch.setattr(R, "check_closure", lambda: None)             # pytest itself is loaded here; see the subprocess test
    cache, out = tmp_path / "cache", tmp_path / "out"
    small = {k: np.ones((1, 3)) for k in "ohlcv"}
    write_world(cache, [date(2026, 1, 5), date(2026, 1, 6), date(2026, 1, 7)], small, ["AAA"], {}, {"AAA": "2834"}, {"AAA": "CS"})
    out.mkdir()
    for f in R.RULE_FILES:
        (out / f).write_text("rules\n")
    (out / "deviations.md").write_text("# Deviations\n")
    monkeypatch.setenv("STUDY_COMMIT", "a" * 40)
    monkeypatch.setenv("STUDY_IMAGE_ID", "sha256:b")
    d = SimpleNamespace(code=code, cache=cache, out=out)
    d.main = lambda *a, now=SUNDAY: R.main([*a, "--cache", str(cache), "--out", str(out)], now=now)

    def sized():
        (out / "cutpoints.json").write_text("{}")
        R.write_json(out / "sizing.json", {"stride": None, "cutpoints_sha256": R.sha256(out / "cutpoints.json"),
                                           "code": {k: R.sha256(p) for k, p in R.frozen_code().items()}})
    d.sized = sized
    return d


def test_the_freeze_lists_every_file_that_decides(desk):
    desk.sized()
    assert desk.main("freeze") == 0
    f = json.loads((desk.out / "freeze.json").read_text())
    assert {f"studies/st_cross/{n}.py" for n in ("__init__", "const", "events", "controls", "outcomes", "stats", "verdict", "report",
                                                 "run")} <= set(f["files"])
    assert {f"short_term_cross/{n}" for n in ("__init__.py", "vendor.py", "engine.py", "groups.json")} <= set(f["files"])
    assert {"prereg.md", "run.sh", "cutpoints.json"} <= set(f["files"])
    assert {"panel/c.npy", "panel/v.npy", "panel/sessions.json", "massive/splits.json.gz", "massive/types/", "massive/sic/"} <= set(f["inputs"])
    assert set(f["versions"]) == {"python", "numpy", "pandas"} and {"commit", "image"} <= set(f)


@pytest.mark.parametrize("stage", ["events", "analyze", "report", "run"])
def test_NEGATIVE_no_stage_runs_without_a_freeze(desk, stage, monkeypatch):
    monkeypatch.setattr(R, "events", lambda *_a: pytest.fail("ran"))
    desk.sized()
    assert desk.main(stage) == 7


CHANGED = [f"studies/st_cross/{p.name}" for p in sorted(STUDY.glob("*.py"))] + [f"short_term_cross/{f}" for f in R.ENGINE_FILES]


@pytest.mark.parametrize("name", CHANGED + ["out/prereg.md", "out/run.sh", "out/cutpoints.json", "cache/panel/c.npy",
                                            "cache/massive/splits.json.gz", "cache/massive/sic/AAA.json"])
def test_NEGATIVE_one_changed_byte_stops_the_study(desk, name, monkeypatch):
    ran = []
    for s in ("events", "analyze", "report"):
        monkeypatch.setattr(R, s, lambda *_a, s=s: ran.append(s))
    desk.sized()
    assert desk.main("freeze") == 0 and desk.main("run") == 0 and ran == ["events", "analyze", "report"]
    p = (desk.code / name) if name in CHANGED else (desk.out.parent / name)
    p.write_bytes(p.read_bytes() + b" ")
    ran.clear()
    assert desk.main("run") == 7 and ran == []


def test_NEGATIVE_a_new_file_another_commit_or_another_version_stops_the_study(desk, monkeypatch):
    for s in ("events", "analyze", "report"):
        monkeypatch.setattr(R, s, lambda *_a: None)
    monkeypatch.setenv("STUDY_COMMIT", "aaa")
    desk.sized()
    assert desk.main("freeze") == 0 and desk.main("run") == 0
    monkeypatch.setenv("STUDY_COMMIT", "bbb")
    assert desk.main("run") == 7
    monkeypatch.setenv("STUDY_COMMIT", "aaa")
    monkeypatch.setattr(R.np, "__version__", "0.0")
    assert desk.main("run") == 7
    monkeypatch.undo()


def test_NEGATIVE_freeze_needs_a_full_size_of_this_very_code(desk):
    assert desk.main("freeze") == 6
    desk.sized()
    s = json.loads((desk.out / "sizing.json").read_text())
    R.write_json(desk.out / "sizing.json", {**s, "stride": 20})
    assert desk.main("freeze") == 6
    R.write_json(desk.out / "sizing.json", s)
    p = desk.code / "studies/st_cross/controls.py"
    text = p.read_text()
    p.write_text(text + "# changed\n")
    assert desk.main("freeze") == 7
    p.write_text(text)
    (desk.out / "cutpoints.json").write_text('{"x930": {}}')
    assert desk.main("freeze") == 7 and not (desk.out / "freeze.json").exists()


def test_a_second_freeze_needs_a_dated_deviation(desk, monkeypatch):
    desk.sized()
    assert desk.main("freeze") == 0
    monkeypatch.setattr(R.EV, "Inputs", lambda *_a: pytest.fail("size ran over a freeze"))
    assert desk.main("freeze") == 7 and desk.main("size") == 7
    with (desk.out / "deviations.md").open("a") as fh:
        fh.write("- 2026-12-31 the reason\n")
    assert desk.main("freeze") == 0
    f = json.loads((desk.out / "freeze.json").read_text())
    assert f["deviations"] == 1 and len(f["earlier"]) == 1
    assert desk.main("freeze") == 7


@pytest.mark.parametrize("key,value", [("STUDY_COMMIT", "a" * 40 + "-dirty"), ("STUDY_COMMIT", "-dirty"), ("STUDY_COMMIT", ""),
                                       ("STUDY_COMMIT", None), ("STUDY_IMAGE_ID", ""), ("STUDY_IMAGE_ID", " "), ("STUDY_IMAGE_ID", None)])
def test_NEGATIVE_no_freeze_of_uncommitted_code_or_without_a_commit_or_an_image(desk, monkeypatch, key, value):
    desk.sized()
    with monkeypatch.context() as mp:
        mp.delenv(key) if value is None else mp.setenv(key, value)
        assert desk.main("freeze") == 7 and not (desk.out / "freeze.json").exists()
    assert desk.main("freeze") == 0


def test_a_freeze_records_that_results_already_existed(desk):
    read = lambda: json.loads((desk.out / "freeze.json").read_text())["outcomes_seen"]           # noqa: E731
    again = lambda: (desk.out / "deviations.md").open("a").write("- 2026-12-31 the reason\n")    # noqa: E731
    desk.sized()
    assert desk.main("freeze") == 0 and read() is False
    again()
    assert desk.main("freeze") == 0 and read() is False               # a second freeze with no result is not marked
    (desk.out / "results.json").write_text("{}")
    again()
    assert desk.main("freeze") == 0 and read() is True
    (desk.out / "results.json").unlink()
    again()
    assert desk.main("freeze") == 0 and read() is True                # taking the file away does not unsee it


FAKE_DOCKER = """#!/bin/sh
echo "$*" >> "$FAKE_LOG"
case "$*" in
  "ps -a "*) ;;
  *ancestor=*) printf "$FAKE_ANCESTORS" ;;
  "ps "*) printf "$FAKE_NAMES" ;;
  *inspect*) echo sha256:fake ;;
esac
"""


@pytest.mark.parametrize("ancestors,names,code", [
    ("cheetah-market-app-api-1\\ncheetah-market-app-cron-1\\n", "cheetah-market-app-api-1\\ncheetah-market-app-cron-1\\n", 0),
    ("", "", 0),
    ("cheetah-market-app-api-1\\nsome-job\\n", "", 4),
    ("x-cheetah-market-app-api-1\\n", "", 4),
    ("", "orh-replay\\n", 4)])
def test_the_launcher_ignores_the_apps_own_containers_and_no_other(tmp_path, ancestors, names, code):
    """verify M1, on a fake docker and a fake git: the real ones are never called."""
    script = RESEARCH / K.STUDY / "run.sh"
    if not script.exists():
        pytest.skip("the study folder is not on this machine")
    fake, log = tmp_path / "bin", tmp_path / "log"
    fake.mkdir()
    for name, text in (("docker", FAKE_DOCKER), ("git", "#!/bin/sh\necho abc\n")):
        (fake / name).write_text(text)
        (fake / name).chmod(0o755)
    env = {"PATH": f"{fake}:/usr/bin:/bin", "FAKE_LOG": str(log), "FAKE_ANCESTORS": ancestors, "FAKE_NAMES": names, "STX_S": str(tmp_path),
           "STX_WT": str(tmp_path), "STX_FAKE_DOW": "6", "STX_FAKE_HM": "1200"}
    r = subprocess.run(["bash", str(script), "smoke"], env=env, capture_output=True, text=True)
    assert r.returncode == code, r.stderr
    runs = [x for x in log.read_text().splitlines() if x.startswith("run ")]
    assert len(runs) == (1 if code == 0 else 0)
    assert all(" cheetah-api:stx-study-20261230 python " in x and "STUDY_IMAGE_ID=sha256:fake" in x for x in runs)


def test_NEGATIVE_the_session_hours_and_bad_arguments_are_refused(desk):
    at = lambda *a: datetime(2026, 12, 30, *a, tzinfo=R.ET)                                      # noqa: E731
    for stage in R.STAGES:
        assert desk.main(stage, now=at(9, 30)) == 2 and desk.main(stage, now=at(16, 4)) == 2
    assert not R.in_session(at(9, 29)) and not R.in_session(at(16, 5)) and not R.in_session(SUNDAY)
    assert desk.main("events", "--stride", "20") == 3 and desk.main("size", "--stride", "1") == 3 and desk.main("nothing") == 3


CHAIN = """
import json, socket, sys
from datetime import datetime
def refuse(*a, **k): raise AssertionError("socket")
socket.socket.connect = refuse
from short_term_cross import vendor as V
V.BOOT_DRAWS, V.PLACEBO_SETS = 60, 10
from studies.st_cross import run as R
now, cache, out = datetime(2026, 12, 27, 12, tzinfo=R.ET), sys.argv[1], sys.argv[2]
R._halves.__doc__
code = {}
for stage in ("size", "freeze", "run"):
    code[stage] = R.main([stage, "--cache", cache, "--out", out], now=now)
    if stage == "size":
        code["outcomes_in_size"] = "studies.st_cross.outcomes" in sys.modules
code["files"] = sorted(R.loaded_app_files())
code["bad"] = sorted({m.split(".")[0] for m in sys.modules} & {"fastapi", "yfinance", "pymongo", "requests", "setups", "sepa", "push", "trading", "chart_maps"})
sys.path.insert(0, out)
import stray
try:
    R.check_closure(); code["stray"] = 0
except R.Stop as exc:
    code["stray"] = exc.code
print("RESULT " + json.dumps(code))
"""


def renamed(world, root):
    """The same synthetic prices under tickers of groups.json, so the chain reads the frozen industries."""
    groups = json.loads((BACKEND / "short_term_cross" / "groups.json").read_text())
    by = {}
    for s, g in sorted(groups.items()):
        by.setdefault(g, []).append(s)
    new = {s: ("ZZNOSIC" if x is None else by["shell" if x == "6770" else x[:2]].pop()) for s, x in world.sic.items()}
    symbols = [new.get(s, s) for s in world.symbols]
    move = lambda d: {new.get(s, s): v for s, v in d.items()}                                    # noqa: E731
    write_world(root, world.days, world.bars, symbols, move(world.splits), move(world.sic), move(world.types))
    return root


def test_the_whole_chain_in_a_fresh_python(world, tmp_path):
    """size, freeze, run on the synthetic world: exit 0, only frozen files loaded, no provider, the texts written."""
    out, cache = tmp_path / "out", renamed(world, tmp_path / "cache")
    out.mkdir()
    for f in R.RULE_FILES:
        (out / f).write_text("rules\n")
    (out / "stray.py").write_text("X = 1\n")
    r = subprocess.run([sys.executable, "-B", "-c", CHAIN, str(cache), str(out)], cwd=BACKEND, capture_output=True, text=True,
                       env={**os.environ, "STUDY_COMMIT": "a" * 40, "STUDY_IMAGE_ID": "sha256:b"})
    assert "RESULT " in r.stdout, r.stdout[-2000:] + r.stderr[-3000:]
    got = json.loads(r.stdout.split("RESULT ")[1])
    assert (got["size"], got["freeze"], got["run"]) == (0, 0, 0), r.stdout[-2000:]
    assert got["outcomes_in_size"] is False and got["bad"] == [] and got["stray"] == 7
    assert set(got["files"]) <= set(json.loads((out / "freeze.json").read_text())["files"])
    assert {"short_term_cross/__init__.py", "studies/st_cross/outcomes.py"} <= set(got["files"])
    res = json.loads((out / "results.json").read_text())
    assert len(res["cells"]) == 39 and len(res["family_b"]) == 36 and sum(c["primary"] for c in res["cells"]) == 1
    assert {(c["arm"], c["h"]) for c in res["cells"]} == {(a, h) for a in E.ARMS for h in (5, 10, 20)}
    assert {c["later"]["level"] for c in res["cells"] if c["primary"]} == {95.0}
    assert {round(c["later"]["level"], 2) for c in res["cells"] if not c["primary"]} == {99.93}
    top = next(c for c in res["cells"] if c["primary"])
    trades = json.loads((out / "headline_trades.json").read_text())
    assert top["later"]["trades"] == len(trades) > 30 and len(res["hand_check"]) == 30
    assert all(t["cross_day"] < t["signal_day"] < t["entry_day"] and t["symbol"] not in t["controls"] for t in trades)
    assert any(t["XN"] is None for t in trades) and any(t["controls"] for t in trades)
    side = {(r["row"], r["arm"]) for r in res["side_rows"]}
    assert {("shrink", "x930"), ("x921_full", "x921"), ("slopes_both", "x930"), ("rs_qqq_5", "x930"), ("rs_sector_63", "x930")} <= side
    assert {(r, a) for r in ("under_252_bars", "no_unfiled_x2", "adr_only", "ge20m", "no_fin", "above", "match_bin", "match5", "match_ind")
            for a in K.SIDE_ARMS} | {("year 2019", "x930"), ("year 2024", "x930")} <= side
    assert {(v, a) for v in K.PB_SIDE for a in ("x930", "full")} <= side and not any("word" in r for r in res["side_rows"])
    assert len(res["date_shift"]) == 12 and not any("word" in d for d in res["date_shift"])
    text = (out / "report.md").read_text()
    seen = "Results already existed when this freeze was made"
    frozen, sizes = json.loads((out / "freeze.json").read_text()), json.loads((out / "sizing.json").read_text())
    assert frozen["outcomes_seen"] is False and seen not in text
    assert seen in REP.report_md(res, sizes, {**frozen, "outcomes_seen": True}, [])
    assert "1 primary test, 74 others" in text and "no edge" not in text and "bounce" not in text.lower()
    assert text.index("Are the controls like the trades?") < text.index("could only see about") < text.index("**Result:")
    sizes = (out / "sizing.md").read_text()
    assert "Match balance" in sizes and "could see, % at 5/10/20" in sizes
    m = json.loads((out / "measured.json").read_text())
    assert set(m["shas"]) == {"vendor.py", "engine.py", "groups.json", "cutpoints.json"} and m["line"].startswith("Measured: ")
    assert m["shas"]["engine.py"] == R.sha256(BACKEND / "short_term_cross" / "engine.py")
    assert m["shas"]["cutpoints.json"] == R.sha256(out / "cutpoints.json")
    for f in ("results.json", "measured.json", "sizing.json"):
        assert "NaN" not in (out / f).read_text()


def test_NEGATIVE_events_written_under_another_freeze_are_refused(tmp_path):
    (tmp_path / "work").mkdir()
    (tmp_path / "work" / "events.npz").write_bytes(b"x")
    R.write_json(tmp_path / "work" / "events.json", {"frozen_at": "a", "npz_sha256": R.sha256(tmp_path / "work" / "events.npz")})
    with pytest.raises(R.Stop) as e:
        R.load_events(tmp_path, {"frozen_at": "b"})
    assert e.value.code == 7
    with pytest.raises(R.Stop) as e:
        R.load_events(tmp_path / "none", {"frozen_at": "b"})
    assert e.value.code == 6


def test_the_study_files_import_no_app_module():
    allowed = {"__future__", "argparse", "bisect", "collections", "datetime", "gzip", "hashlib", "json", "math", "numpy", "os", "pandas",
               "pathlib", "platform", "short_term_cross", "statistics", "sys", "time", "typing", "zoneinfo"}
    for p in STUDY.glob("*.py"):
        for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            names = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module] if isinstance(n, ast.ImportFrom) and not n.level else []
            assert {x.split(".")[0] for x in names} <= allowed, p.name


def test_a_measured_line_of_a_null_names_the_size_and_no_win_rate():
    cell = {"arm": "full_pb", "h": 10, "primary": True, "word": W.NOT_SHOWN, "why": "x", "later": {"trades": 9, "win_rate": 0.7},
            "reads": W.sentence(W.NOT_SHOWN, "", 0.94)}
    frozen = {"frozen_at": "t", "files": {**{f"short_term_cross/{k}": k for k in REP.ENGINE_KEYS}, "cutpoints.json": "c"}}
    m = REP.measured({"cells": [cell]}, frozen)
    assert m["line"] == "Measured: not shown; this test could only see about 0.9% or more" and "70" not in m["line"]
    m = REP.measured({"cells": [{**cell, "word": W.LEAD, "reads": W.LEAD}]}, frozen)
    assert m["line"].endswith("Forward check not readable before 2028-08-16")
