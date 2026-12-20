"""Hermetic tests for chart_maps/news_overnight_track.py — the 🧾 track record (spec news_track/build/spec.md §3.3,
WP be-track). Ajay 2026-12-20: "... also maintaing a track record... of if the reaction is actual winrate".

Fakes only (a FakeColl whose `find` is the ONE method it answers), synthetic label / reaction docs on real market
days, plus the FROZEN real-docs capture of 2026-12-20 (fixtures/news_overnight/live_track_docs_2026_12_20.json).
Every expected number is derived through the measure engine M from the same docs, never typed. N = negative case.
"""
from __future__ import annotations

import copy
import io
import json
import random
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from chart_maps import news_overnight as NO
from chart_maps import news_overnight_core as C
from chart_maps import news_overnight_track as T
from studies import news_overnight_measure as M
from studies import news_overnight_track_interval_probe as PROBE

SRC = Path(T.__file__).read_text(encoding="utf-8")
FIXTURE = Path(__file__).parent / "fixtures" / "news_overnight" / "live_track_docs_2026_12_20.json"
MODEL = next(iter(C.NO_MODEL_CUTOFF_GUARD))
GUARD = date.fromisoformat(C.NO_MODEL_CUTOFF_GUARD[MODEL])
NOW = datetime(2027, 1, 15, 21, 0, tzinfo=timezone.utc)
EMPTY_SUMMARY = "Track record: no session scored before the open has settled yet."


# ── fakes ─────────────────────────────────────────────────────────────────────────────────────────────────────
class FakeColl:
    """`find(flt, projection)` only; every other attribute is recorded and REFUSED."""

    def __init__(self, rows=(), *, raise_find=False):
        self.rows = [copy.deepcopy(r) for r in rows]
        self.raise_find = raise_find
        self.calls = []

    def __bool__(self):
        raise NotImplementedError("Collection objects do not implement truth value testing or bool()")

    def find(self, flt=None, projection=None):
        self.calls.append(("find", copy.deepcopy(flt), copy.deepcopy(projection)))
        if self.raise_find:
            raise RuntimeError("store read failed")
        return iter(copy.deepcopy([d for d in self.rows if all(d.get(k) == v for k, v in (flt or {}).items())]))

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)

        def _call(*a, **k):
            self.calls.append((name, a))
            raise AssertionError("unexpected store call %s" % name)
        return _call


@pytest.fixture(autouse=True)
def _clean_memo():
    T._reset()
    yield
    T._reset()


# ── synthetic docs ────────────────────────────────────────────────────────────────────────────────────────────
def days(n, start=GUARD):
    d = start if C.is_session(start) else C.next_session(start)
    out = []
    while len(out) < n:
        out.append(d.isoformat())
        d = C.next_session(d)
    return out


_WORD = {"bull": "YES", "bear": "NO", "none": "UNKNOWN", "refused": C.REFUSED}
_SEQ = [0]


def lab(sess, sym, side, *, live=True, model=MODEL, pv=C.NO_PROMPT_VERSION):
    _SEQ[0] += 1
    i = _SEQ[0]
    return {"session": sess, "prompt_version": pv, "ticker": sym, "label": _WORD[side], "model": model,
            "article_id": "a%06d" % i, "published_epoch": 1790000000 + i, "publisher": "P", "name": sym,
            "scored_before_open": bool(live)}


def rx(sess, sym, oc, *, gap=0.001, state="final", prev_close=10.0):
    return {"session": sess, "symbol": sym, "state": state, "oc": oc, "gap": gap, "prev_close": prev_close}


def build(spec):
    """spec rows: (session, symbol, side, live, oc, gap, prev_close). oc None → no reaction doc (pending);
    oc "no_bars" → a no_bars reaction doc. A repeated (session, symbol) adds a label, not a second reaction."""
    labels, reactions, seen = [], [], set()
    for sess, sym, side, live, oc, gap, pc in spec:
        labels.append(lab(sess, sym, side, live=live))
        if (sess, sym) in seen or oc is None:
            seen.add((sess, sym))
            continue
        seen.add((sess, sym))
        if oc == "no_bars":
            reactions.append(rx(sess, sym, None, gap=None, state="no_bars", prev_close=None))
        else:
            reactions.append(rx(sess, sym, oc, gap=gap, prev_close=pc))
    return labels, reactions


def serve(labels, reactions, *, now=NOW, ci=True, verdicts=()):
    return T.served(now, labels=FakeColl(labels), reactions=FakeColl(reactions), verdicts=FakeColl(verdicts), ci=ci)


def one_session(live=True, s=None):
    s = s or days(1)[0]
    return build([
        (s, "AAA", "bull", live, 0.02, 0.010, 12.0), (s, "BBB", "bull", live, -0.01, 0.004, 12.0),
        (s, "CCC", "bull", live, 0.01, -0.003, 3.0), (s, "DDD", "bear", live, -0.03, -0.02, 12.0),
        (s, "EEE", "bear", live, 0.005, 0.001, 12.0), (s, "FFF", "none", live, 0.01, 0.002, 12.0),
        (s, "GGG", "none", live, -0.02, -0.001, 12.0)])


def floor_docs(n_sessions=None, bull_names=None, bear_names=None, bull_syms=None, bear_syms=None, *, live=True,
               seed=5):
    """Exactly the requested counts (defaults = M's floors), every session with both legs >= M.MIN_LEG_NAMES."""
    n = M.NO_MIN_SESSIONS if n_sessions is None else n_sessions
    sess = days(n)
    g = random.Random(seed)
    spec = []
    for side, total, nsym, pre in (("bull", bull_names or M.NO_MIN_NAMES, bull_syms or M.NO_MIN_SYMBOLS, "B"),
                                   ("bear", bear_names or M.NO_MIN_NAMES, bear_syms or M.NO_MIN_SYMBOLS, "R")):
        per = [total // n + (1 if i < total % n else 0) for i in range(n)]
        k = 0
        for i, s in enumerate(sess):
            for _ in range(per[i]):
                spec.append((s, "%s%03d" % (pre, k % nsym), side, live, g.gauss(0.0, 0.02), g.gauss(0.0, 0.01),
                             g.choice([3.0, 12.0])))
                k += 1
    for s in sess:
        for j in range(2):
            spec.append((s, "N%03d" % j, "none", live, g.gauss(0.0, 0.02), g.gauss(0.0, 0.01), 12.0))
    return build(spec)


def rows_of(labels, reactions):
    return M.build_rows(labels, reactions)[0]


def pct(x, dp):
    return None if x is None else round(C.frac_to_pct(x), dp)


def walk_strings(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from walk_strings(v)
    elif isinstance(o, (list, tuple)):
        for v in o:
            yield from walk_strings(v)


def real_docs():
    d = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return d, datetime.fromisoformat(d["captured_at_iso"].replace("Z", "+00:00"))


# 1 ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_01_settled_session_row_equals_measure_engine():
    labels, reactions = one_session()
    p = serve(labels, reactions)
    rows = rows_of(labels, reactions)
    (row,) = p["sessions"]
    assert row["state"] == T.ROW_FINAL and row["scored"] == T.SCORED_BEFORE
    oc, gp = M._side_stats(rows, "oc"), M._side_stats([r for r in rows if r["gap"] is not None], "gap")
    for side in ("bull", "bear"):
        s, g = oc[side], gp[side]
        assert row[side]["final"] == s["n"] and row[side]["names"] == s["n"]
        assert row[side]["wins"] == int(round(s["hit_rate"] * s["n"]))
        assert row[side]["win_rate_pct"] == pct(s["hit_rate"], T.TR_RATE_DP)
        assert row[side]["mean_pct"] == pct(s["mean"], T.TR_PCT_DP)
        assert row[side]["gap_final"] == g["n"] and row[side]["gap_wins"] == int(round(g["hit_rate"] * g["n"]))
        assert row[side]["gap_win_rate_pct"] == pct(g["hit_rate"], T.TR_RATE_DP)
        assert row[side]["gap_mean_pct"] == pct(g["mean"], T.TR_PCT_DP)
    up = sum(1 for r in rows if r["oc"] > 0)
    dn = sum(1 for r in rows if r["oc"] < 0)
    assert row["base"]["final"] == len(rows) == 7 and row["base"]["up"] == up and row["base"]["down"] == dn
    assert row["base"]["up_rate_pct"] == pct(up / len(rows), T.TR_RATE_DP)
    assert row["base"]["down_rate_pct"] == pct(dn / len(rows), T.TR_RATE_DP)
    assert "href" not in row


# 2 ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_02_N_pending_names_counted_never_a_loss():
    s = days(1)[0]
    labels, reactions = one_session(s=s)
    extra_l, extra_r = build([(s, "PPP", "bull", True, None, None, None), (s, "QQQ", "none", True, None, None, None)])
    p = serve(labels + extra_l, reactions + extra_r)
    base = serve(labels, reactions)
    (row,), (row0,) = p["sessions"], base["sessions"]
    assert row["state"] == T.ROW_PARTIAL
    assert row["bull"]["pending"] == 1 and row["bull"]["names"] == 4 and row["bull"]["final"] == 3
    assert row["base"]["pending"] == 2 and row["base"]["names"] == 9 and row["base"]["final"] == 7
    for side in ("bull", "bear"):
        for k in ("wins", "win_rate_pct", "mean_pct"):
            assert row[side][k] == row0[side][k]
    assert row["base"]["up_rate_pct"] == row0["base"]["up_rate_pct"]


# 3 ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_03_N_no_bars_counted_excluded_and_a_no_bars_session():
    s1, s2 = days(2)
    labels, reactions = one_session(s=s1)
    nb_l, nb_r = build([(s1, "NB1", "bull", True, "no_bars", None, None)])
    p = serve(labels + nb_l, reactions + nb_r)
    row = p["sessions"][0]
    assert row["state"] == T.ROW_FINAL and row["bull"]["no_bars"] == 1 and row["base"]["no_bars"] == 1
    assert row["bull"]["final"] == 3 and row["base"]["final"] == 7
    only_l, only_r = build([(s2, "NB2", "bull", True, "no_bars", None, None),
                            (s2, "NB3", "bear", True, "no_bars", None, None)])
    q = serve(only_l, only_r)
    (r2,) = q["sessions"]
    assert r2["state"] == T.ROW_NO_BARS and r2["scored"] is None
    for side in ("bull", "bear"):
        assert r2[side]["win_rate_pct"] is None and r2[side]["mean_pct"] is None and r2[side]["wins"] == 0
    assert r2["base"]["up_rate_pct"] is None and r2["base"]["down_rate_pct"] is None
    assert q["counts"]["sessions_no_bars"] == 1 and q["cumulative"] == {"live": None, "late": None}


# 4 ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_04_N_before_cutoff_and_refused_only_sessions_never_listed():
    good_l, good_r = one_session()
    old = C.prev_session(GUARD)                                     # a market day before the model's guard date
    bad_l, bad_r = build([(old.isoformat(), "OLD1", "bull", True, 0.05, 0.01, 12.0),
                          (old.isoformat(), "OLD2", "bear", True, -0.05, -0.01, 12.0)])
    p, ref = serve(good_l + bad_l, good_r + bad_r), serve(good_l, good_r)
    assert [r["session"] for r in p["sessions"]] == [r["session"] for r in ref["sessions"]]
    assert p["cumulative"] == ref["cumulative"]
    assert p["counts"]["names_before_cutoff"] == 2 and p["counts"]["sessions_before_cutoff"] == 1
    assert p["left_out_line"] == "Left out: 2 name-sessions from 1 session before the model's cutoff date."
    # an unknown model has no floor (the measure's live rule)
    unk = [dict(d, model="someone/else:1b") for d in bad_l]
    q = serve(unk, bad_r)
    assert [r["session"] for r in q["sessions"]] == [old.isoformat()] and q["left_out_line"] is None
    # a session with ONLY refused labels
    s9 = days(3)[2]
    rl, rr = build([(s9, "RRR", "refused", True, 0.01, 0.0, 12.0)])
    r = serve(good_l + rl, good_r + rr)
    assert s9 not in [x["session"] for x in r["sessions"]]
    assert r["counts"]["sessions_refused_only"] == 1 and r["counts"]["sessions_before_cutoff"] == 0
    assert r["left_out_line"] is None


# 5 ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_05_N_zero_name_side_is_blank_never_zero_percent():
    s = days(1)[0]
    labels, reactions = build([(s, "AAA", "bull", True, 0.02, 0.01, 12.0), (s, "BBB", "bull", True, -0.01, 0.0, 12.0),
                               (s, "NNN", "none", True, -0.02, 0.0, 12.0)])
    p = serve(labels, reactions)
    for blk in (p["sessions"][0]["bear"], p["cumulative"]["live"]["bear"]):
        assert blk["win_rate_pct"] is None and blk["mean_pct"] is None and blk["wins"] == 0
    line = p["summary_line"]
    bear_part = line.split("bearish won", 1)[1]
    assert bear_part.startswith(" 0/0 (\u2014)") and "mean \u2014" in bear_part
    assert "(0%)" not in bear_part and "(0.0%)" not in bear_part


# 6 ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_06_N_exactly_zero_is_a_win_for_neither_side():
    s = days(1)[0]
    labels, reactions = build([(s, "A0", "bull", True, 0.0, 0.0, 12.0), (s, "A1", "bull", True, 0.01, 0.01, 12.0),
                               (s, "B0", "bear", True, 0.0, 0.0, 12.0), (s, "B1", "bear", True, -0.01, -0.01, 12.0)])
    row = serve(labels, reactions)["sessions"][0]
    assert row["bull"]["wins"] == 1 and row["bear"]["wins"] == 1
    assert row["base"]["up"] == 1 and row["base"]["down"] == 1 and row["base"]["final"] == 4
    assert row["bull"]["gap_wins"] == 1 and row["bear"]["gap_wins"] == 1


# 7 ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _nan_case():
    s = days(1)[0]
    labels, reactions = one_session(s=s)
    extra_l, extra_r = build([(s, "NAN", "bull", True, 0.01, 0.0, 12.0), (s, "INF", "bear", True, -0.01, 0.0, 12.0)])
    extra_r[0]["oc"] = float("nan")
    extra_r[1]["gap"] = float("inf")
    extra_r[1]["prev_close"] = float("-inf")
    return labels + extra_l, reactions + extra_r


def test_07_N_no_nan_anywhere_in_any_fixture():
    real, at = real_docs()
    cases = [one_session(), one_session(live=False), _nan_case(), floor_docs(), ([], [])]
    for labels, reactions in cases:
        json.dumps(serve(labels, reactions, ci=False), allow_nan=False)
    json.dumps(serve(real["labels"], real["reactions"], now=at), allow_nan=False)
    p = serve(*_nan_case())
    row = p["sessions"][0]
    assert row["bull"]["no_bars"] == 1                                  # NaN open→close = no usable bar (M's rule)
    assert row["bear"]["final"] == 3 and row["bear"]["gap_final"] == 2  # inf gap left out of the gap columns only
    assert p["cumulative"]["live"]["price"]["unknown"] == 1


# 8 ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_08_N_check_and_other_prompt_versions_never_read():
    s = days(1)[0]
    labels, reactions = one_session(s=s)
    chk = [dict(d, prompt_version=C.NO_CHECK_VERSION, ticker="CHK" + str(i)) for i, d in enumerate(labels)]
    oth = [dict(d, prompt_version="other_v1", ticker="OTH" + str(i)) for i, d in enumerate(labels)]
    extra_r = [rx(s, d["ticker"], 0.05) for d in chk + oth]
    out, every, _ = T.session_rows(labels + chk + oth, reactions + extra_r, now=NOW)
    assert {r["symbol"] for r in every} == {d["ticker"] for d in labels}
    assert out[0]["base"]["names"] == len(labels)
    p = serve(chk + oth, extra_r)
    assert p["sessions"] == [] and p["cumulative"] == {"live": None, "late": None}


# 9 ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_09_open_and_pending_states_and_the_pending_line():
    s1, s2 = days(2)
    labels, reactions = one_session(s=s1)
    pend_l, _ = build([(s2, "P1", "bull", True, None, None, None), (s2, "P2", "none", True, None, None, None)])
    during = datetime.fromisoformat(s1 + "T15:00:00-05:00")
    p_open = serve(labels, reactions, now=during)
    assert p_open["sessions"][0]["state"] == T.ROW_OPEN and p_open["pending_line"] is None
    p = serve(labels + pend_l, reactions)
    st = {r["session"]: r["state"] for r in p["sessions"]}
    assert st == {s1: T.ROW_FINAL, s2: T.ROW_PENDING}
    assert p["pending_line"] == "1 closed session not settled yet (2 names). The nightly job settles a session after its close."
    for w in ("Open a session's page", "cron", "scheduled"):        # 2026-12-21: the nightly job settles (spec 3.6)
        assert w not in p["pending_line"]
    c = p["counts"]
    assert c["sessions_open"] + c["sessions_pending"] + c["sessions_settled"] + c["sessions_no_bars"] \
        == c["sessions_listed"] == 2
    assert c["names_final_live"] + c["names_final_late"] == c["names_final"] == 7 and c["names_pending"] == 2


# 10 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_10_sessions_newest_first_and_rows_all_is_measure_rows():
    sess = days(4)
    labels, reactions = [], []
    for s in random.Random(3).sample(sess, len(sess)):
        l_, r_ = one_session(s=s)
        labels += l_
        reactions += r_
    out, every, _ = T.session_rows(labels, reactions, now=NOW)
    got = [r["session"] for r in out]
    assert got == sorted(sess, reverse=True) and all(a > b for a, b in zip(got, got[1:]))
    assert every == M.build_rows(labels, reactions)[0]
    assert [r["session"] for r in serve(labels, reactions, ci=False)["sessions"]] == got


# 11 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_11_scored_before_and_after_the_open_never_pooled():
    s1, s2, s3 = days(3)
    late_l, late_r = one_session(live=False, s=s1)
    # (i) only late labels
    p = serve(late_l, late_r)
    row = p["sessions"][0]
    assert row["scored"] == T.SCORED_AFTER and all(row[k]["live"] == 0 for k in ("bull", "bear", "base"))
    assert p["cumulative"]["live"] is None and p["cumulative"]["late"]["base"]["final"] == 7
    assert p["state"] == T.STATE_EMPTY and p["summary_line"] == EMPTY_SUMMARY
    assert p["late_line"] == ("7 name-sessions in 1 session were scored after the open \u2014 the label was not on "
                              "screen before the move. Shown apart, never pooled.")
    # (ii) fully live
    live_l, live_r = one_session(live=True, s=s2)
    q = serve(live_l, live_r)
    assert q["sessions"][0]["scored"] == T.SCORED_BEFORE and q["late_line"] is None
    assert q["cumulative"]["live"]["base"]["final"] == 7 and q["cumulative"]["late"] is None
    # (iii) a mixed session
    mix_l, mix_r = build([(s3, "M1", "bull", True, 0.02, 0.0, 12.0), (s3, "M2", "bull", True, 0.01, 0.0, 12.0),
                          (s3, "M3", "bull", False, -0.04, 0.0, 12.0), (s3, "M4", "bear", False, 0.03, 0.0, 12.0),
                          (s3, "M5", "none", True, -0.01, 0.0, 12.0)])
    L, R = late_l + live_l + mix_l, late_r + live_r + mix_r
    m = serve(L, R)
    mrow = [r for r in m["sessions"] if r["session"] == s3][0]
    assert mrow["scored"] == T.SCORED_MIXED and mrow["base"]["live"] == 3 and mrow["bull"]["live"] == 2
    every = rows_of(L, R)
    lv, lt = [r for r in every if r["live"]], [r for r in every if not r["live"]]
    assert not ({(r["session"], r["symbol"]) for r in lv} & {(r["session"], r["symbol"]) for r in lt})
    assert len(lv) + len(lt) == len(every)
    cum = m["cumulative"]
    assert cum["live"]["base"]["final"] == len(lv) and cum["late"]["base"]["final"] == len(lt)
    assert cum["live"]["bull"]["final"] == M._side_stats(lv)["bull"]["n"]
    assert cum["late"]["bull"]["final"] == M._side_stats(lt)["bull"]["n"]
    assert T.kind_block(every, T.KIND_LIVE, ci=False) == T.kind_block(lv, T.KIND_LIVE, ci=False)   # its own split
    assert T.kind_block(every, T.KIND_LATE, ci=False) == T.kind_block(lt, T.KIND_LATE, ci=False)
    assert T.kind_block(every, T.KIND_LIVE, ci=False)["base"]["final"] == len(lv)
    # (iv) the same split as M.measure
    sp = M.measure(L, R, [])["splits"]
    assert cum["live"]["base"]["final"] == sp["live"]["names"] and cum["late"]["base"]["final"] == sp["backfill"]["names"]
    # (v) one label before and one after the open → LATE
    v_l, v_r = build([(s2, "TWO", "bull", True, 0.02, 0.0, 12.0), (s2, "TWO", "bull", False, 0.02, 0.0, 12.0)])
    (r_two,) = [r for r in rows_of(v_l, v_r)]
    assert r_two["live"] is False
    assert serve(v_l, v_r)["cumulative"]["live"] is None
    # (vi) no number of a late name reaches state, state_line, summary_line or cost
    ref = serve(live_l, live_r)
    for k in ("state", "state_line", "summary_line", "cost"):
        assert serve(live_l + late_l, live_r + late_r)[k] == ref[k]


# 12 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_12_kind_block_floors_exactly_at_and_one_short():
    labels, reactions = floor_docs()
    rows = rows_of(labels, reactions)
    blk = T.kind_block(rows, T.KIND_LIVE, ci=False)
    have = M._counts(rows)
    assert blk["have"] == have and blk["too_small"] is False and blk["too_small"] == M._too_small(have)
    ss = M._side_stats(rows)
    assert blk["bull"]["final"] == ss["bull"]["n"] and blk["bear"]["final"] == ss["bear"]["n"]
    assert blk["bull"]["win_rate_pct"] == pct(ss["bull"]["hit_rate"], T.TR_RATE_DP)
    assert blk["floors"] == {"sessions": M.NO_MIN_SESSIONS, "names": M.NO_MIN_NAMES, "symbols": M.NO_MIN_SYMBOLS}
    assert blk["study_sessions"] == have["sessions"] == M.NO_MIN_SESSIONS
    assert serve(labels, reactions, ci=False)["state"] == T.STATE_DESCRIPTIVE
    for args in ((M.NO_MIN_SESSIONS - 1,), (None, M.NO_MIN_NAMES - 1), (None, None, None, M.NO_MIN_SYMBOLS - 1)):
        r = rows_of(*floor_docs(*args))
        b = T.kind_block(r, T.KIND_LIVE, ci=False)
        assert b["too_small"] is True and M._too_small(M._counts(r)) is True
    assert T.kind_block([], T.KIND_LIVE) is None
    assert T.kind_block(rows, T.KIND_LATE) is None                       # every row is live → no late block


# 13 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _multi_rows():
    sess = days(6)
    g = random.Random(17)
    spec = []
    for i, s in enumerate(sess):
        nb, nr = (3, 2) if i % 3 else (1, 4)                            # some sessions under M.MIN_LEG_NAMES bullish
        for j in range(nb):
            spec.append((s, "B%d" % j, "bull", True, g.gauss(0, 0.02), 0.0, 12.0))
        for j in range(nr):
            spec.append((s, "R%d" % j, "bear", True, g.gauss(0, 0.02), 0.0, 12.0))
        for j in range(3):
            spec.append((s, "N%d" % j, "none", True, g.gauss(0, 0.02), 0.0, 12.0))
    return rows_of(*build(spec))


def test_13_excess_identity_and_interval_rules(monkeypatch):
    rows = _multi_rows()
    ex = T.excess(rows, ci=False)
    for side, pick, good in (("bull", lambda t: t > 0, lambda v: v > 0), ("bear", lambda t: t < 0, lambda v: v < 0)):
        diffs, mdiffs = [], []
        for s in sorted({r["session"] for r in rows}):
            rs = [r for r in rows if r["session"] == s]
            sd = [r for r in rs if pick(r["total"])]
            if len(sd) < M.MIN_LEG_NAMES:
                continue
            diffs.append(sum(good(r["oc"]) for r in sd) / len(sd) - sum(good(r["oc"]) for r in rs) / len(rs))
            mdiffs.append(sum(r["oc"] for r in sd) / len(sd) - sum(r["oc"] for r in rs) / len(rs))
        assert ex[side]["sessions"] == len(diffs) > 0
        assert ex[side]["win_pts"] == pct(sum(diffs) / len(diffs), T.TR_RATE_DP)
        assert ex[side]["mean_pct"] == pct(sum(mdiffs) / len(mdiffs), T.TR_PCT_DP)
    assert ex["bull"]["mean_pct"] == pct(M.long_only(rows)[0], T.TR_PCT_DP)

    # (ii) while too_small: every interval null AND no bootstrap runs
    def _boom(*a, **k):
        raise AssertionError("bootstrap ran")
    monkeypatch.setattr(M, "boot_ci", _boom)
    p = serve(*build([(r["session"], r["symbol"], "bull" if r["total"] > 0 else "bear" if r["total"] < 0 else "none",
                       True, r["oc"], r["gap"], r["prev_close"]) for r in rows]))
    live = p["cumulative"]["live"]
    assert live["too_small"] is True
    for side in ("bull", "bear"):
        assert live["excess"][side]["win_ci_pts"] == [None, None] and live["excess"][side]["mean_ci_pct"] == [None, None]
    assert p["cost"]["gross_ci_pct"] == [None, None]
    monkeypatch.undo()

    # (iii) above the floors: the wider of M's two clusters, deterministic per seed
    frows = rows_of(*floor_docs(seed=9))
    b1 = T.kind_block(frows, T.KIND_LIVE)
    b2 = T.kind_block(frows, T.KIND_LIVE)
    b3 = T.kind_block(frows, T.KIND_LIVE, seed=M.SEED + 1)
    assert json.dumps(b1, sort_keys=True) == json.dumps(b2, sort_keys=True)
    assert b1["excess"] != b3["excess"]
    lvl = 1.0 - M.ALPHA
    for side in ("bull", "bear"):
        e = b1["excess"][side]
        lo, hi = e["win_ci_pts"]
        assert lo is not None and lo <= e["win_pts"] <= hi
        for key, derived, dp in (("win_ci_pts", T._win_rows(frows, side), T.TR_RATE_DP),
                                 ("mean_ci_pct", T._mean_rows(frows, side), T.TR_PCT_DP)):
            want = T._wider(M.boot_ci(derived, "long_only", M._rng(M.SEED, "lo_boot_sym"), cluster="symbol", level=lvl),
                            M.boot_ci(derived, "long_only", M._rng(M.SEED, "lo_boot_sess"), cluster="session",
                                      level=lvl))
            assert e[key] == [pct(want[0], dp), pct(want[1], dp)]
    assert b1["excess_lines"][0].endswith(" \u00b7 95%% interval %s to %s pts" % (
        T._signed(b1["excess"]["bull"]["win_ci_pts"][0], 1), T._signed(b1["excess"]["bull"]["win_ci_pts"][1], 1)))

    # (iv) the critic's two cases: never a zero-width interval
    s0 = days(1)[0]
    four = rows_of(*build([(s0, y, "bull", True, 0.01, 0.0, 12.0) for y in ("AAPL", "JACK", "MCD", "TSM")]
                          + [(s0, "N%d" % j, "none", True, (-1) ** j * 0.01, 0.0, 12.0) for j in range(4)]))
    assert T._excess_ci(T._win_rows(four, "bull")) == [None, None]
    ten = days(10)
    one = rows_of(*build([(s, "AAPL", "bull", True, 0.01 if i < 6 else -0.01, 0.0, 12.0) for i, s in enumerate(ten)]
                         + [(s, "N%d" % j, "none", True, 0.005, 0.0, 12.0) for s in ten for j in range(3)]))
    assert T._excess_ci(T._win_rows(one, "bull")) == [None, None]

    # (v) _wider
    assert T._wider((None, 1.0), (0.0, 1.0)) == [None, None] and T._wider((0.0, 1.0), (None, None)) == [None, None]
    assert T._wider((0.0, 2.0), (0.5, 1.0)) == [0.0, 2.0]
    assert T._wider((0.0, 1.0), (1.0, 2.0)) == [1.0, 2.0]               # a tie → the second (session) pair

    # (vi) no interval key inside any pooled dict
    def no_ci(o, pooled=False):
        if isinstance(o, dict):
            if pooled:
                assert not [k for k in o if "ci" in k], o
            for k, v in o.items():
                if k == "excess":
                    continue
                no_ci(v, pooled or k in ("bull", "bear", "base", "price"))
        elif isinstance(o, list):
            for v in o:
                no_ci(v, pooled)
    no_ci(serve(*floor_docs(seed=9)))
    real, at = real_docs()
    no_ci(serve(real["labels"], real["reactions"], now=at))

    # (vii) coverage through the shipped probe script (fixed seeds; test tolerance, not the measured number)
    cov = PROBE.simulate(10, 60, PROBE.ASSUMED_SHARED_SD, PROBE.ASSUMED_OWN_SD, reps=40, seed=PROBE.SIM_SEED, draws=200)
    assert cov["reps_with_interval"] >= 35
    assert cov["excess_cover"] >= 0.85
    assert cov["pooled_base_cover"] < cov["excess_cover"]


# 14 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_14_cost_block_every_level_from_the_measure(monkeypatch):
    rows = rows_of(*floor_docs(seed=9))
    cb = T.cost_block(rows, ci=True, too_small=False)
    blk = M._block(rows, "long_short", M.SEED, M.ALPHA)
    assert cb["levels_bps"] == list(M.COSTS_BPS) and cb["verdict_bps"] == M.VERDICT_COST_BPS
    assert cb["round_trips"] == M._ROUND_TRIPS["long_short"] and cb["paper_break_bps"] == T.TR_PAPER_BREAK_BPS
    assert T.TR_PAPER_BREAK_BPS in M.COSTS_BPS and M.VERDICT_COST_BPS in M.COSTS_BPS
    for b in M.COSTS_BPS:
        assert cb["net_pct"][str(b)] == pct(M.long_short(rows, b)[0], T.TR_PCT_DP)
    assert cb["net_pct"] == {k: pct(v, T.TR_PCT_DP) for k, v in blk["net"].items()}
    assert cb["gross_pct"] == pct(blk["gross"], T.TR_PCT_DP)
    want = T._wider(blk["gross_ci95"], blk["gross_ci95_sess"])
    assert cb["gross_ci_pct"] == [pct(want[0], T.TR_PCT_DP), pct(want[1], T.TR_PCT_DP)]
    assert cb["line"].endswith("The verdict is read at %d bps." % M.VERDICT_COST_BPS)
    assert " / ".join(str(b) for b in M.COSTS_BPS) in cb["line"]
    assert cb["citation_label"] == C.NO_CITATION_LABEL + " " + T.TR_COST_SECTION
    monkeypatch.setattr(M, "COSTS_BPS", (7, 13))
    monkeypatch.setattr(T, "TR_PAPER_BREAK_BPS", 33)
    cb2 = T.cost_block(rows, ci=False)
    assert "after 7 / 13 bps" in cb2["line"] and set(cb2["net_pct"]) == {"7", "13"}
    assert cb2["paper_line"] == "The paper's own trade is unprofitable at 33 bps round-trip."
    monkeypatch.undo()
    # N — no session with M.MIN_LEG_NAMES names on both sides
    thin = rows_of(*one_session())                                     # 3 bullish, 2 bearish …
    thin = [r for r in thin if not (r["total"] < 0 and r["symbol"] == "EEE")]   # … now 1 bearish
    c0 = T.cost_block(thin)
    assert c0["gross_pct"] is None and set(c0["net_pct"].values()) == {None} and c0["n_sessions"] == 0
    assert c0["line"] == ("Long-short: no session scored before the open yet with %d or more names on both sides."
                          % M.MIN_LEG_NAMES)
    # N — served computes it on the LIVE rows only
    s = days(2)
    live_l, live_r = one_session(live=True, s=s[0])
    late_l, late_r = build([(s[1], "L%d" % j, "bull" if j < 3 else "bear", False, 0.05 if j < 3 else -0.05, 0.0, 12.0)
                            for j in range(6)])
    p = serve(live_l + late_l, live_r + late_r, ci=False)
    live_rows = rows_of(live_l, live_r)
    all_rows = rows_of(live_l + late_l, live_r + late_r)
    assert p["cost"] == T.cost_block(live_rows, ci=False)
    assert p["cost"]["gross_pct"] != T.cost_block(all_rows, ci=False)["gross_pct"]


# 15 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_15_price_split_is_the_measures(monkeypatch):
    s = days(1)[0]
    L, R = build([(s, "P1", "bull", True, 0.02, 0.0, 3.0), (s, "P2", "bull", True, 0.01, 0.0, M.PRICE_SPLIT_USD),
                  (s, "P3", "bear", True, -0.01, 0.0, 8.0), (s, "P4", "bear", True, 0.01, 0.0, 9.0),
                  (s, "P5", "none", True, 0.01, 0.0, None)])
    rows = rows_of(L, R)
    ps = T.price_split(rows)
    sp = M.measure(L, R, [])["splits"]
    assert ps["le"]["base"]["final"] == sp["price_le_5"]["names"] == 2
    assert ps["gt"]["base"]["final"] == sp["price_gt_5"]["names"] == 2
    assert ps["unknown"] == 1 and ps["split_usd"] == M.PRICE_SPLIT_USD
    assert ps["le"]["bull"]["final"] == 2                              # exactly AT the split → le
    assert ps["le"]["label"] == "prior close \u2264 $%g" % M.PRICE_SPLIT_USD
    monkeypatch.setattr(M, "PRICE_SPLIT_USD", 7.5)
    ps2 = T.price_split(rows)
    assert ps2["le"]["label"] == "prior close \u2264 $7.5" and ps2["gt"]["label"] == "prior close > $7.5"


# 16 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_16_empty_store_and_N_store_down_never_raises():
    p = serve([], [])
    assert p["ok"] is True and p["state"] == T.STATE_EMPTY and p["sessions"] == []
    assert p["cumulative"] == {"live": None, "late": None} and p["summary_line"] == EMPTY_SUMMARY
    down = T.served(NOW)                                               # C.coll is None under pytest
    raising = T.served(NOW, labels=FakeColl(raise_find=True), reactions=FakeColl())
    raising2 = T.served(NOW, labels=FakeColl([]), reactions=FakeColl(raise_find=True))
    for d in (down, raising, raising2):
        assert d["ok"] is False and d["reason"] == NO.STATE_STORE_DOWN and d["state_line"] == NO.STATE_STORE_DOWN
        assert d["summary_line"] is None and T.summary_line(d) is None
        assert d["sessions"] == [] and d["cumulative"] == {"live": None, "late": None}
        json.dumps(d, allow_nan=False)
    for bad in (None, "x", [], {"ok": False, "cumulative": {"live": None}}, {"cumulative": {"live": None}}):
        assert T.summary_line(bad) is None


# 17 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_17_reads_only_find_and_source_guards():
    labels, reactions = one_session()
    L, R = FakeColl(labels), FakeColl(reactions)
    V = FakeColl([{"prompt_version": C.NO_PROMPT_VERSION, "verdict": "too_small", "written_at_iso": "2027-01-01T00:00:00Z",
                   "primary": {"n_sessions": 1, "n_long": 3, "n_short": 2}},
                  {"prompt_version": C.NO_PROMPT_VERSION, "verdict": "bogus", "written_at_iso": "2026-01-01T00:00:00Z"}])
    p = T.served(NOW, labels=L, reactions=R, verdicts=V)
    assert {c[0] for c in L.calls + R.calls + V.calls} == {"find"}
    assert L.calls == [("find", {"prompt_version": C.NO_PROMPT_VERSION}, {"title": 0})]     # 2026-12-21: url kept (C.read_excluded)
    assert R.calls == [("find", {}, {"session": 1, "symbol": 1, "state": 1, "oc": 1, "gap": 1, "prev_close": 1})]
    assert V.calls[0][1] == {"prompt_version": C.NO_PROMPT_VERSION}
    assert p["badge"] == C.VERDICT_BADGES["too_small"] and p["measured"] is False and "too small" in p["verdict_line"]
    assert serve(labels, reactions)["badge"] == T._BADGE_UNMEASURED == NO.served()["badge"]
    for absent in ("llm", "grouped_daily", "load_prices", "bulk_cached_frames", "insert_one", "update_one", "bounce",
                   ".settle(", "score(", "numpy", "default_rng", "news_overnight_chip"):
        assert absent not in SRC, absent
    for present in ("M.build_rows(", "M._side_stats(", "M.long_only(", "M.long_short(", "M.boot_ci(", "M._too_small(",
                    "M._counts(", "C.frac_to_pct("):
        assert present in SRC, present


# 18 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _store(monkeypatch, labels, reactions):
    colls = {C.LABELS: FakeColl(labels), C.REACTIONS: FakeColl(reactions), C.VERDICTS: FakeColl([])}
    monkeypatch.setattr(C, "coll", lambda name: colls.get(name))
    return colls


def test_18_cached_line_single_flight_and_N_never_stores_a_failure(monkeypatch):
    spawned = []
    assert T.cached_line(NOW, spawn=spawned.append) is None and len(spawned) == 1
    assert T.cached_line(NOW, spawn=spawned.append) is None and len(spawned) == 1      # still running → no second
    # N — a not-ok refresh (store down) leaves a cold memo cold
    spawned.pop()()
    assert T._MEMO["line"] is None and T._MEMO["at"] == 0.0 and T._MEMO["running"] is False
    # a good refresh, ci=False (no bootstrap)
    colls = _store(monkeypatch, *floor_docs(seed=9))

    def _boom(*a, **k):
        raise AssertionError("bootstrap ran")
    monkeypatch.setattr(M, "boot_ci", _boom)
    assert T.cached_line(NOW, spawn=spawned.append) is None and len(spawned) == 1
    spawned.pop()()
    line = T._MEMO["line"]
    assert isinstance(line, str) and line.startswith("Track record \u00b7") and T._MEMO["at"] == NOW.timestamp()
    before = sum(len(c.calls) for c in colls.values())
    assert T.cached_line(NOW, spawn=spawned.append) == line and spawned == []
    assert sum(len(c.calls) for c in colls.values()) == before                          # ZERO store calls
    # stale → the old line and one spawn; a failed refresh keeps the line AND its clock
    later = NOW + timedelta(seconds=C.NO_REFRESH_SEC + 1)
    assert T.cached_line(later, spawn=spawned.append) == line and len(spawned) == 1
    monkeypatch.setattr(C, "coll", lambda name: None)
    spawned.pop()()
    assert T._MEMO["line"] == line and T._MEMO["at"] == NOW.timestamp()
    assert T.cached_line(later, spawn=spawned.append) == line and len(spawned) == 1
    monkeypatch.setattr(T, "served", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x")))
    spawned.pop()()
    assert T._MEMO["line"] == line and T._MEMO["at"] == NOW.timestamp() and T._MEMO["running"] is False

    # a raising spawn never raises out and frees the flight
    def _bad(fn):
        raise RuntimeError("no threads")
    T._reset()
    assert T.cached_line(NOW, spawn=_bad) is None and T._MEMO["running"] is False
    assert T.cached_line(NOW, spawn=spawned.append) is None and len(spawned) == 1
    assert T.cached_line(NOW, start=False, spawn=spawned.append) is None and len(spawned) == 1
    # N — a cold memo never holds the "no session" sentence after a failure
    spawned.pop()()
    assert T._MEMO["line"] is None


def test_18b_served_with_ci_refreshes_the_memo_only_when_ok():
    labels, reactions = one_session()
    T.served(NOW)                                                      # store down
    assert T._MEMO["line"] is None
    p = serve(labels, reactions, ci=False)
    assert T._MEMO["line"] is None and p["ok"] is True
    p = serve(labels, reactions, ci=True)
    assert T._MEMO["line"] == p["summary_line"] and T._MEMO["at"] == NOW.timestamp()


# 19 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_19_summary_line_names_count_rate_base_and_mean_per_side():
    labels, reactions = one_session()
    p = serve(labels, reactions)
    live = p["cumulative"]["live"]
    bu, be, ba = live["bull"], live["bear"], live["base"]
    want = ("Track record \u00b7 1 session scored before the open: bullish won %d/%d (%.1f%%) vs base \u2191 %.1f%%, "
            "mean %s%% \u00b7 bearish won %d/%d (%.1f%%) vs base \u2193 %.1f%%, mean %s%% \u00b7 %s"
            % (bu["wins"], bu["final"], bu["win_rate_pct"], ba["up_rate_pct"], T._signed(bu["mean_pct"], 2),
               be["wins"], be["final"], be["win_rate_pct"], ba["down_rate_pct"], T._signed(be["mean_pct"], 2),
               C.VERDICT_BADGES["too_small"]))
    assert p["summary_line"] == want == T.summary_line(p)
    q = serve(*floor_docs(seed=9), ci=False)
    assert q["cumulative"]["live"]["too_small"] is False
    assert not q["summary_line"].endswith(C.VERDICT_BADGES["too_small"])
    assert q["summary_line"].startswith("Track record \u00b7 %d sessions scored" % M.NO_MIN_SESSIONS)


# 20 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_20_cli_show_exit_codes():
    labels, reactions = one_session()
    out = io.StringIO()
    rc = T.main(["show", "--no-ci"], stdout=out, labels=FakeColl(labels), reactions=FakeColl(reactions),
                verdicts=FakeColl([]), now=NOW)
    lines = out.getvalue().splitlines()
    assert rc == T.EXIT_OK == 0 and len(lines) == 1 and json.loads(lines[0])["ok"] is True
    out = io.StringIO()
    assert T.main(["show"], stdout=out) == T.EXIT_STORE == 3
    assert json.loads(out.getvalue())["reason"] == NO.STATE_STORE_DOWN
    for bad in (["nope"], [], ["show", "--bogus"]):
        out = io.StringIO()
        assert T.main(bad, stdout=out) == T.EXIT_ARGS == 2
        assert json.loads(out.getvalue()) ["reason"] == "bad_args"


# 21 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_21_wording_built_from_the_constants(monkeypatch):
    p = serve([], [])
    assert p["state_line"] == ("No session scored before the open has settled yet. A session's row fills from the day "
                               "after it closes, once it is settled.")
    labels, reactions = one_session()
    q = serve(labels, reactions)
    h, f = q["cumulative"]["live"]["have"], q["cumulative"]["live"]["floors"]
    assert q["state"] == T.STATE_TOO_SMALL
    assert q["state_line"] == (
        "%s to read \u2014 %d of %d sessions with %d+ names a side \u00b7 %d bullish / %d bearish of %d name-sessions a "
        "side \u00b7 %d / %d of %d symbols a side. Descriptive only."
        % (C.VERDICT_BADGES["too_small"], h["sessions"], M.NO_MIN_SESSIONS, M.MIN_LEG_NAMES, h["bull_names"],
           h["bear_names"], M.NO_MIN_NAMES, h["bull_symbols"], h["bear_symbols"], M.NO_MIN_SYMBOLS))
    r = serve(*floor_docs(seed=9), ci=False)
    assert r["state_line"] == ("Descriptive only \u2014 the verdict is read at the pre-set looks (%s sessions), not "
                               "here." % ", ".join(str(x) for x in M.LOOK_SESSIONS))
    ex = q["cumulative"]["live"]["excess"]["bull"]
    assert q["cumulative"]["live"]["excess_lines"][0] == (
        "Scored before the open \u00b7 \U0001F7E2 bullish vs the same day's names: win rate %s pts \u00b7 mean %s%% "
        "(1 session with %d+ bullish names) \u00b7 TOO SMALL, no interval"
        % (T._signed(ex["win_pts"], 1), T._signed(ex["mean_pct"], 2), M.MIN_LEG_NAMES))
    assert len(q["cumulative"]["live"]["excess_lines"]) == 2 and "bearish names" in q["cumulative"]["live"]["excess_lines"][1]
    assert q["cost"]["line"].startswith("Long-short, mean a session: ")
    assert "(1 session with %d+ names a side)" % M.MIN_LEG_NAMES in q["cost"]["line"]
    assert q["cost"]["paper_line"] == "The paper's own trade is unprofitable at %d bps round-trip." % T.TR_PAPER_BREAK_BPS
    monkeypatch.setattr(M, "NO_MIN_SESSIONS", 61)
    assert "of 61 sessions" in serve(labels, reactions)["state_line"]
    monkeypatch.setattr(M, "MIN_LEG_NAMES", 3)
    q3 = serve(labels, reactions)
    assert "(1 session with 3+ bullish names)" in q3["cumulative"]["live"]["excess_lines"][0]
    assert q3["cost"]["line"].startswith("Long-short: no session scored before the open yet with 3 or more")
    assert "3 or more names on that side" in q3["note"] and q3["min_leg_names"] == 3
    monkeypatch.undo()
    s1, s2 = days(2)
    pl, _ = build([(s2, "P1", "bull", True, None, None, None)])
    ll, lr = one_session(live=False, s=s1)
    w = serve(ll + pl, lr)
    assert w["late_line"].startswith("7 name-sessions in 1 session were scored after the open")
    assert w["pending_line"] == "1 closed session not settled yet (1 names). The nightly job settles a session after its close."
    real, at = real_docs()
    for payload in (p, q, r, w, serve(real["labels"], real["reactions"], now=at), T.served(NOW)):
        for s in walk_strings(payload):
            assert "backfill" not in s.lower() and "bounce" not in s.lower(), s


# 22 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_22_real_frozen_capture_invariants():
    real, at = real_docs()
    p = T.served(at, labels=FakeColl(real["labels"]), reactions=FakeColl(real["reactions"]), verdicts=FakeColl([]))
    json.dumps(p, allow_nan=False)
    rows = rows_of(real["labels"], real["reactions"])
    late_rows = [r for r in rows if not r["live"]]
    c = p["counts"]
    assert p["ok"] is True and c["names_final_live"] == 0 and c["names_final"] == len(rows) == len(late_rows) > 0
    assert p["cumulative"]["live"] is None and p["state"] == T.STATE_EMPTY and p["summary_line"] == EMPTY_SUMMARY
    late = p["cumulative"]["late"]
    ss, sg = M._side_stats(late_rows, "oc"), M._side_stats([r for r in late_rows if r["gap"] is not None], "gap")
    for side in ("bull", "bear"):
        assert late[side]["final"] == ss[side]["n"] and late[side]["win_rate_pct"] == pct(ss[side]["hit_rate"], 1)
        assert late[side]["mean_pct"] == pct(ss[side]["mean"], 2) and late[side]["gap_final"] == sg[side]["n"]
    assert late["base"]["final"] == len(late_rows) == M.measure(real["labels"], real["reactions"], [])["splits"]["backfill"]["names"]
    sess = p["sessions"]
    assert all(a["session"] > b["session"] for a, b in zip(sess, sess[1:]))
    assert sess[0]["state"] == T.ROW_OPEN
    (r18,) = [r for r in sess if r["session"] == "2026-12-18"]
    assert r18["state"] == T.ROW_PARTIAL and r18["scored"] == T.SCORED_AFTER
    assert c["sessions_open"] + c["sessions_pending"] + c["sessions_settled"] + c["sessions_no_bars"] == c["sessions_listed"]
    assert len(late["excess_lines"]) == 1 and "bullish" in late["excess_lines"][0]
    assert late["excess_lines"][0].endswith(" \u00b7 %s, no interval" % C.VERDICT_BADGES["too_small"])
    for side in ("bull", "bear"):
        assert late["excess"][side]["win_ci_pts"] == [None, None] and late["excess"][side]["mean_ci_pct"] == [None, None]
    assert p["cost"]["gross_ci_pct"] == [None, None] and p["cost"]["n_sessions"] == 0
    assert p["late_line"].startswith("%d name-sessions in %d session" % (len(late_rows), late["sessions"]))
