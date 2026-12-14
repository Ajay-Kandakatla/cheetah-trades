"""⏰ time-window strip — "which window are we in" + plain share words (spec twin rev 2 §3.1 / §4 be, 2026-12-13).

Ajay 2026-12-13, verbatim, looking at "33.8% of winners vs 9.5% of clock": "I need to know which winder we are in.. I
don't understand 33% vs 9.5".

Pins: every served string == its template % numbers read from the study file; the row reads "<pct>% of winners start
their biggest move <start>–<end> — <multiple>× the average pace" (the served multiple, never the two percentages
divided), the clock share only in the fold base line [C1]; `_clock_pct()` is the ONE clock-share formula and W1's fold
sentence computes its base share from the clock it prints [C2]; `quiet_text` survives a raising `shares()` [C3]; no
"normal" / "here" on anything this change builds [C1, C5]; `words` serves "NOW:" and "no window"; the DST Friday fixture
case == the real build. NEGATIVES throughout.
"""
from __future__ import annotations

import copy
import json
import re
from datetime import datetime

import pytest
from zoneinfo import ZoneInfo

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import time_windows as TW
from tests.test_gajjala_time_windows_2026_11_24 import _hits
from tests.test_gajjala_time_windows_clock_2026_12_09 import NEW_FIGURES, _script

ET = ZoneInfo("America/New_York")
TUE = datetime(2026, 12, 8, 12, 0, tzinfo=ET)
WED = datetime(2026, 12, 9, 12, 0, tzinfo=ET)
FRI = datetime(2026, 12, 11, 12, 0, tzinfo=ET)
SAT = datetime(2026, 12, 12, 12, 0, tzinfo=ET)
EVE = datetime(2026, 12, 23, 12, 0, tzinfo=ET)
HALF = datetime(2026, 12, 24, 12, 0, tzinfo=ET)
XMAS = datetime(2026, 12, 25, 12, 0, tzinfo=ET)
DST_FRI = datetime(2027, 3, 12, 12, 0, tzinfo=ET)
ALL_DAYS = (TUE, WED, FRI, SAT, EVE, HALF, XMAS, DST_FRI)
ADMIN = "ajaykandakatla@gmail.com"
NEW_TPLS = ("PACE_TPL", "QUIET_UNTIL_TPL", "SHORT_TPL", "REST_SHORT_TPL", "BASE_TPL", "CLOCK_TPL", "REST_CLOCK_TPL")
BAD_C1_C5 = re.compile(r"normal|\bhere\b", re.I)
# Two served strings carried "here" BEFORE this change and the spec keeps them byte-unchanged (§3.1 "Unchanged:
# _w2_text, CAVEAT_TPL"): W2 `text` ("…started here (the close into after hours)") and `caveat_text`. Any OTHER hit fails.
PRE_EXISTING_HERE = ("text", "caveat_text")


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)
    TW._load.cache_clear()
    yield
    TW._load.cache_clear()


def _data() -> dict:
    return json.loads(TW.DATA_PATH.read_text(encoding="utf-8"))


def _row(tbl, bucket):
    return next(r for r in tbl if r["bucket"] == bucket)


def _clock_min(s: dict) -> int:
    return sum(b - a for a, b in (TW._clock(r["bucket"]) for r in s["burst"]))


def _k(q: dict, start: str, end: str) -> int:
    return sum(v for k, v in q.items() if start <= k < end)


def _w(p, key):
    return next(w for w in p["windows"] if w["key"] == key)


def _blocks(p):
    """Today's block and the next session's (when served)."""
    yield p
    if p.get("next"):
        yield p["next"]


def _row_strings(p):
    """(name, string) of every ROW form on today + next."""
    for b in _blocks(p):
        for w in b["windows"]:
            if w.get("short_text"):
                yield (w["key"], w["start"], w["end"]), w["short_text"]
            if w.get("rest"):
                yield ("rest", w["rest"]["start"], w["rest"]["end"]), w["rest"]["short_text"]


def _fold_strings(p):
    for b in _blocks(p):
        for w in b["windows"]:
            for s in (w.get("text"), w.get("clock_text"), (w.get("rest") or {}).get("clock_text")):
                if s:
                    yield s


def _paths(obj, path=()):
    """(path, string) of every served string."""
    if isinstance(obj, str):
        yield path, obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from _paths(v, path + (k,))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _paths(v, path + (i,))


def _file_span(d: dict, start: str, end: str) -> tuple:
    """(pct, clock_pct, multiple) recomputed from the raw JSON — the study script's own formulas."""
    s = d[TW.SAMPLE]
    q, n, cm = s["burst_quarter_k"], _row(s["burst"], TW.W1_BUCKET)["n"], _clock_min(s)
    k, m = _k(q, start, end), TW._hm(end) - TW._hm(start)
    return round(100 * k / n, 1), round(100 * m / cm, 1), round((k / n) / (m / cm), 1)


def _w1_expected(x: dict, base: float) -> str:
    t = (("%s %s–%s ET: %s%% of the winners' biggest %d-minute burst started in this hour — " + TW.PACE_TPL + ". "
          + TW.BASE_TPL)
         % (TW.W1_LABEL, x["w1_start"], x["w1_end"], x["w1_burst_pct"], x["burst_window_min"], x["w1_multiple"],
            x["w1_start"], x["w1_end"], base, x["clock_start"], x["clock_end"]))
    if x["first_pct"] is not None:
        t += (" %s%% started %s–%s, inside GG's first %d minutes — he takes no trades then."
              % (x["first_pct"], x["open"], x["first_end"], x["first_n"]))
    return t


# ── every served string of §3.1, from the file ───────────────────────────────────────────────────────────────────────
def test_every_served_string_is_its_template_of_the_file():
    d = _data()
    x = TW.numbers(d)
    p = TW.build(WED)
    w1, w2 = _w(p, TW.W1_KEY), _w(p, TW.W2_KEY)
    r = w1["rest"]
    cs, ce = x["clock_start"], x["clock_end"]
    p1, c1, m1 = _file_span(d, x["w1_start"], x["w1_end"])
    p2, c2, m2 = _file_span(d, x["w2_start"], x["w2_end"])
    pf, _cf, mf = _file_span(d, x["open"], x["first_end"])
    pr, cr, mr = _file_span(d, x["first_end"], x["w1_end"])
    assert w1["short_text"] == TW.SHORT_TPL % (p1, x["w1_start"], x["w1_end"], m1)
    assert w2["short_text"] == TW.SHORT_TPL % (p2, x["w2_start"], x["w2_end"], m2)
    assert r["short_text"] == TW.REST_SHORT_TPL % (pr, x["first_end"], x["w1_end"], mr)
    assert w1["quiet_text"] == TW.QUIET_UNTIL_TPL % (TW.QUIET_LABEL, x["first_end"])
    assert w1["text"] == _w1_expected(x, c1)
    assert w2["clock_text"] == TW.CLOCK_TPL % (TW.W2_LABEL, p2, x["w2_start"], x["w2_end"], m2,
                                               x["w2_start"], x["w2_end"], c2, cs, ce)
    assert r["clock_text"] == TW.REST_CLOCK_TPL % (TW.QUIET_LABEL, x["open"], x["first_end"], pf, mf,
                                                   pr, x["first_end"], x["w1_end"], mr,
                                                   x["first_end"], x["w1_end"], cr, cs, ce)
    assert w1["clock_text"] is None and w2["quiet_text"] is None and w2["rest"] is None
    assert p["words"] == {"next": "next", "in": "in", "ends_in": "ends in", "now": "NOW:", "none": "no window"}
    for w, (pc, cp, mu) in ((w1, (p1, c1, m1)), (w2, (p2, c2, m2))):       # payload keys unchanged, numbers unchanged
        assert (w["pct"], w["clock_pct"], w["multiple"]) == (pc, cp, mu)
    assert (r["pct"], r["clock_pct"], r["multiple"]) == (pr, cr, mr)


def test_the_served_multiple_is_not_the_printed_percentages_divided():
    """The row prints the served multiple (unrounded counts) — on the real file that differs from pct ÷ clock_pct."""
    w1 = _w(TW.build(WED), TW.W1_KEY)
    divided = round(w1["pct"] / w1["clock_pct"], 1)
    assert divided != w1["multiple"]
    assert f"{w1['multiple']}×" in w1["short_text"] and f"{divided}×" not in w1["short_text"]


def test_the_figures_his_screenshot_asked_about():
    """The spec's prototype strings, typed once here (the test may type a figure; the module may not)."""
    p = TW.build(WED)
    w1, w2 = _w(p, TW.W1_KEY), _w(p, TW.W2_KEY)
    assert w1["short_text"] == "33.8% of winners start their biggest move 09:30–10:30 — 3.5× the average pace"
    assert w2["short_text"] == "22.7% of winners start their biggest move 15:00–17:00 — 1.2× the average pace"
    assert w1["rest"]["short_text"] == "13.0% of winners start their biggest move 09:45–10:30 — 1.8× the average pace"
    assert w1["quiet_text"] == "⏳ GG no-trade until 09:45"
    assert ("09:30–10:30 is 9.5% of the 09:30–20:00 clock we track — the share an even spread would put there."
            in w1["text"])


# ── wording [C1, C5] ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_template_shapes():
    assert TW.SHORT_TPL.endswith(TW.PACE_TPL)
    assert TW.REST_SHORT_TPL is TW.SHORT_TPL
    for name in ("CLOCK_TPL", "REST_CLOCK_TPL"):
        t = getattr(TW, name)
        assert TW.SHORT_TPL in t and t.endswith(TW.BASE_TPL), name
    counts = {"PACE_TPL": 1, "QUIET_UNTIL_TPL": 2, "SHORT_TPL": 4, "BASE_TPL": 5, "CLOCK_TPL": 10, "REST_CLOCK_TPL": 14}
    for name, n in counts.items():
        assert len(re.findall(r"%[sd]", getattr(TW, name))) == n, name
    assert TW.WORDS["now"] == "NOW:" and TW.WORDS["none"] == "no window"
    assert {"next", "in", "ends_in"} <= set(TW.WORDS)


def test_NEGATIVE_no_new_template_says_normal_or_here():
    for name in NEW_TPLS:
        assert not BAD_C1_C5.search(getattr(TW, name)), name
    assert not BAD_C1_C5.search(" ".join(TW.WORDS.values()))


@pytest.mark.parametrize("now", ALL_DAYS, ids=lambda d: d.date().isoformat())
def test_NEGATIVE_no_served_string_says_normal_or_a_new_here(now):
    p = TW.build(now)
    for path, s in _paths(p):
        if not BAD_C1_C5.search(s):
            continue
        assert "normal" not in s.lower(), (path, s)
        leaf = path[-1]
        assert leaf in PRE_EXISTING_HERE, (path, s)
        if leaf == "text":                                           # only W2's unchanged after-hours sentence
            assert s.startswith(TW.W2_LABEL), (path, s)
        else:
            assert path == ("caveat_text",), (path, s)
    for s in list(s for _n, s in _row_strings(p)) + list(_fold_strings(p)):
        if s.startswith(TW.W2_LABEL + " "):                          # W2 `text` — unchanged by this spec
            continue
        assert not BAD_C1_C5.search(s), s


def test_NEGATIVE_the_here_guard_bites():
    assert BAD_C1_C5.search("33.8% start here") and BAD_C1_C5.search("3.5× a normal hour")
    assert not BAD_C1_C5.search("where there") and not BAD_C1_C5.search("the average pace")


@pytest.mark.parametrize("now", ALL_DAYS, ids=lambda d: d.date().isoformat())
def test_NEGATIVE_row_strings_carry_no_clock_share(now):
    p = TW.build(now)
    rows = list(_row_strings(p))
    assert rows or p["state"] != "ok"
    for (_name, start, end), s in rows:
        assert not re.search(r"of clock|\bvs\b", s), s
        assert s.count("%") == 1 and s.count("×") == 1, s
        assert f"{start}–{end}" in s, s                             # its OWN span
        assert "clock we track" not in s and "even spread" not in s, s
    for s in _fold_strings(p):
        if s.startswith(TW.W2_LABEL + " "):                          # W2 `text`: the unchanged after-hours sentence
            continue
        assert "clock we track" in s and s.count(" the average pace") >= 1, s


def test_row_spans_are_their_own():
    p = TW.build(WED)
    x = TW.numbers(_data())
    names = {n[0]: (n[1], n[2]) for n, _s in _row_strings(p)}
    assert names[TW.W1_KEY] == (x["w1_start"], x["w1_end"])
    assert names["rest"] == (x["first_end"], x["w1_end"])
    assert names[TW.W2_KEY] == (x["w2_start"], x["w2_end"])
    w1 = _w(p, TW.W1_KEY)
    assert f"{x['w1_start']}–{x['w1_end']}" not in w1["rest"]["short_text"]


# ── [C2] one clock-share formula ─────────────────────────────────────────────────────────────────────────────────────
def test_clock_pct_is_the_one_formula_on_the_real_file():
    d = _data()
    x = TW.numbers(d)
    sh = TW.shares(d, x)
    w1_min = TW._hm(x["w1_end"]) - TW._hm(x["w1_start"])
    stored = _row(d[TW.SAMPLE]["burst"], TW.W1_BUCKET)["null_pct"]
    assert TW._clock_pct(w1_min, x["clock_min"]) == x["w1_clock_pct"] == stored == sh["w1"]["clock_pct"]
    assert f"{TW._clock_pct(w1_min, x['clock_min'])}%" in _w(TW.build(WED), TW.W1_KEY)["text"]


def test_span_and_w1_text_both_call_clock_pct(monkeypatch):
    """A sentinel _clock_pct shows up in BOTH the span dict and W1's fold sentence — no second copy of the formula."""
    monkeypatch.setattr(TW, "_clock_pct", lambda minutes, clock_min: 77.7)
    d = _data()
    x = TW.numbers(d)
    sh = TW.shares(d, x)
    assert {sh[k]["clock_pct"] for k in ("w1", "w2", "first", "rest")} == {77.7}
    assert "is 77.7% of the" in TW._w1_text(x)


def test_NEGATIVE_w1_text_never_reads_the_stored_clock_share():
    x = TW.numbers(_data())
    t = TW._w1_text(x)
    assert TW._w1_text(dict(x, w1_clock_pct=-123.4)) == t
    assert TW._w1_text(dict(x, w1_clock_pct="SENTINEL")) == t


def _relabelled(tmp_path):
    """A study file whose LAST burst bucket ends one hour earlier (the peak table untouched — AH_BUCKET keys it)."""
    d = copy.deepcopy(_data())
    last = d[TW.SAMPLE]["burst"][-1]
    end = TW._clock(last["bucket"])[1]
    new_end = TW._fmt(end - 60)
    last["bucket"] = last["bucket"].replace(TW._fmt(end), new_end)
    path = tmp_path / "winner_time_of_day_relabelled.json"
    path.write_text(json.dumps(d), encoding="utf-8")
    return d, path, new_end


def test_the_clock_span_is_read_relabelled_file(tmp_path):
    real = TW.numbers(_data())
    d, path, new_end = _relabelled(tmp_path)
    x = TW.numbers(d)
    assert x["clock_end"] == new_end and x["clock_min"] == real["clock_min"] - 60
    p = TW.build(WED, path=path)
    assert p["state"] == "ok"
    w1, w2 = _w(p, TW.W1_KEY), _w(p, TW.W2_KEY)
    clock = f"{x['clock_start']}–{new_end}"
    base = TW._clock_pct(TW._hm(x["w1_end"]) - TW._hm(x["w1_start"]), x["clock_min"])
    assert base != real["w1_clock_pct"] and x["w1_multiple"] != real["w1_multiple"]
    for s in (w1["text"], w2["clock_text"], w1["rest"]["clock_text"]):
        assert f"the {clock} clock we track" in s, s
    assert f" is {base}% of the {clock} clock" in w1["text"]
    assert f"— {x['w1_multiple']}× the average pace" in w1["text"]
    assert w1["text"] == _w1_expected(x, base)


def test_NEGATIVE_relabelled_file_never_prints_the_stored_share_or_the_old_clock(tmp_path):
    real = TW.numbers(_data())
    d, path, _new_end = _relabelled(tmp_path)
    stored = _row(d[TW.SAMPLE]["burst"], TW.W1_BUCKET)["null_pct"]
    assert stored == real["w1_clock_pct"]                            # the file's stored share did NOT move
    p = TW.build(WED, path=path)
    w1, w2 = _w(p, TW.W1_KEY), _w(p, TW.W2_KEY)
    old_clock = f"{real['clock_start']}–{real['clock_end']}"
    assert not re.search(r"(?<![\d.])%s%%" % re.escape(str(stored)), w1["text"]), w1["text"]
    for s in (w1["text"], w2["clock_text"], w1["rest"]["clock_text"]):
        assert old_clock not in s, s


# ── words / no now_at ────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("now", ALL_DAYS, ids=lambda d: d.date().isoformat())
def test_words_carry_now_and_none_on_every_day(now):
    p = TW.build(now)
    assert p["words"] == TW.WORDS and p["words"] is not TW.WORDS
    assert p["words"]["now"] == TW.WORDS["now"] and p["words"]["none"] == TW.WORDS["none"]
    assert "now_at" not in json.dumps(p)


def test_fault_payload_words_carry_now_and_none(tmp_path):
    p = TW.build(WED, path=tmp_path / "absent.json")
    assert p["state"] == "fault" and p["words"] == TW.WORDS and {"now", "none"} <= set(p["words"])
    assert "now_at" not in json.dumps(p)


# ── [C3] quiet_text is independent of the share ──────────────────────────────────────────────────────────────────────
def _boom(*a, **k):
    raise RuntimeError("boom")


def test_NEGATIVE_shares_raising_keeps_quiet_text(monkeypatch):
    x = TW.numbers(_data())
    monkeypatch.setattr(TW, "shares", _boom)
    p = TW.build(WED)
    w1, w2 = _w(p, TW.W1_KEY), _w(p, TW.W2_KEY)
    for w in (w1, w2):
        assert w["short_text"] is None and w["clock_text"] is None and w["rest"] is None
    assert w1["quiet_text"] == TW.QUIET_UNTIL_TPL % (TW.QUIET_LABEL, x["first_end"])
    assert w2["quiet_text"] is None


def test_NEGATIVE_off_the_slot_grid_keeps_quiet_text_and_the_row(monkeypatch):
    monkeypatch.setattr(GC, "NO_TRADE_AFTER_OPEN_MIN", 20)
    x = TW.numbers(_data())
    p = TW.build(WED)
    w1 = _w(p, TW.W1_KEY)
    assert w1["rest"] is None
    assert w1["quiet_text"] == TW.QUIET_UNTIL_TPL % (TW.QUIET_LABEL, TW._fmt(TW._hm(x["open"]) + 20))
    assert w1["short_text"] == TW.SHORT_TPL % (w1["pct"], w1["start"], w1["end"], w1["multiple"])


# ── closed / half / DST ──────────────────────────────────────────────────────────────────────────────────────────────
def test_half_day_never_names_the_second_wave_in_the_new_strings():
    for b in (TW.build(HALF), TW.build(EVE)["next"]):
        assert [w["key"] for w in b["windows"]] == [TW.W1_KEY]
        for w in b["windows"]:
            for s in (w["short_text"], w["clock_text"], w["quiet_text"], w["rest"]["short_text"],
                      w["rest"]["clock_text"]):
                assert TW.W2_LABEL not in (s or "")


def test_closed_days_keep_their_day_text():
    assert TW.build(SAT)["day_text"] == TW.CLOSED_DAY_TPL % "weekend"
    assert TW.build(XMAS)["day_text"] == TW.CLOSED_DAY_TPL % "holiday 2026-12-25"


def test_dst_friday_fixture_case_equals_the_build():
    mod = _script()
    assert mod.CASES["dst_friday"] == DST_FRI
    fx = json.loads(mod.OUT.read_text(encoding="utf-8"))
    case = fx["cases"]["dst_friday"]
    assert case == json.loads(json.dumps(TW.build(DST_FRI)))
    assert case["windows"][0]["start_at"].endswith("-05:00")
    assert case["next"]["date"] == "2027-03-15" and case["next"]["windows"][0]["start_at"].endswith("-04:00")
    assert case["words"] == TW.WORDS


def test_every_fixture_case_serves_the_new_words():
    mod = _script()
    fx = json.loads(mod.OUT.read_text(encoding="utf-8"))
    assert set(fx["cases"]) == set(mod.CASES) | {mod.FAULT_CASE}
    for name, case in fx["cases"].items():
        assert case["words"] == TW.WORDS, name
        for w in case["windows"]:
            if w.get("short_text"):
                assert w["short_text"].endswith(TW.PACE_TPL % w["multiple"]), name


# ── wording guards / source guards ───────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("now", ALL_DAYS, ids=lambda d: d.date().isoformat())
def test_NEGATIVE_no_win_rate_wording_on_any_day(now):
    bad = re.compile(r"win rate|winners win|win %|winning %|ideal|always-on|bounce", re.I)
    for path, s in _paths(TW.build(now)):
        assert not bad.search(s), (path, s)
        assert ADMIN not in s


def test_NEGATIVE_the_module_still_types_no_study_number():
    from pathlib import Path
    src = Path(TW.__file__).read_text(encoding="utf-8")
    code = "\n".join(l for l in src.splitlines() if not l.lstrip().startswith("#"))
    code = re.sub(r'""".*?"""', "", code, flags=re.S)
    code = code.replace(TW.COST_STUDY_REPORT, "")
    assert _hits(code) == []
    assert [f for f in NEW_FIGURES if f in code] == []
    assert "I need to know which winder we are in" in src           # his sentence lives in the docstring only
    assert "I need to know which winder" not in code
