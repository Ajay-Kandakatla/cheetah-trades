"""⏰ clock strip (2026-12-09) — the additive keys on GET /chart-maps/gajjala/time-windows.

Ajay 2026-12-09, verbatim: "we have done some ideal time for trading can you add that some where on the page to show
clock and may be like an indicator or tag to show our ideal time and percentage of winenrs".

Pins (spec ggclock rev 2 §3.1 / §4 be-payload): every span's share of the burst starts, clock share and multiple ==
the study file by key (the script's own null formula) [C1]; W1's `rest` after GG's no-trade span [C2]; ISO instants;
the next open session; closed / half-day marker; caveat; costs line; every additive key raising leaves the ten legacy
keys byte-identical [C6]; the FE fixture == the real build [C7]. NEGATIVES throughout.
"""
from __future__ import annotations

import importlib.util
import json
import logging
import re
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from zoneinfo import ZoneInfo

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import time_windows as TW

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
LEGACY = ["kind", "date", "closed", "closed_reason", "half_day", "state", "windows", "note", "source_text", "fault_text"]
LEGACY_W = ["key", "start", "end", "label", "text"]
ADDITIVE = ["quiet", "next", "day_text", "caveat_text", "cost_text", "words"]
SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "gajjala_time_windows_fixture_2026_12_09.py"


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


def _mins(start: str, end: str) -> int:
    return TW._hm(end) - TW._hm(start)


def _sh():
    d = _data()
    x = TW.numbers(d)
    return d, x, TW.shares(d, x)


def _w(p, key):
    return next(w for w in p["windows"] if w["key"] == key)


def _strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _strings(v)


# ── [C1] shares by key, against the JSON ─────────────────────────────────────────────────────────────────────────────
def test_shares_read_the_file_by_key():
    d, x, sh = _sh()
    s = d[TW.SAMPLE]
    q, n, cm = s["burst_quarter_k"], _row(s["burst"], TW.W1_BUCKET)["n"], _clock_min(s)
    spans = {"w1": (x["w1_start"], x["w1_end"]), "w2": (x["w2_start"], x["w2_end"]),
             "first": (x["open"], x["first_end"]), "rest": (x["first_end"], x["w1_end"])}
    for name, (a, b) in spans.items():
        k, m = _k(q, a, b), _mins(a, b)
        assert sh[name]["pct"] == round(100 * k / n, 1), name
        assert sh[name]["clock_pct"] == round(100 * m / cm, 1), name
        assert sh[name]["multiple"] == round((k / n) / (m / cm), 1), name
    assert x["clock_min"] == cm and x["n_burst"] == n


def test_shares_tie_to_the_legacy_numbers():
    _d, x, sh = _sh()
    assert sh["w1"]["pct"] == x["w1_burst_pct"]
    assert sh["w1"]["clock_pct"] == x["w1_clock_pct"]                   # the file's own null_pct
    assert sh["w1"]["multiple"] == x["w1_multiple"]
    assert sh["w2"]["pct"] == x["w2_burst_pct"]
    assert sh["first"]["pct"] == x["first_pct"]


def test_the_figures_and_the_count_re_add():
    d, _x, sh = _sh()
    assert tuple(sh["w1"].values()) == (33.8, 9.5, 3.5)
    assert tuple(sh["w2"].values()) == (22.7, 19.0, 1.2)
    assert tuple(sh["first"].values()) == (20.8, 2.4, 8.7)
    assert tuple(sh["rest"].values()) == (13.0, 7.1, 1.8)
    s = d[TW.SAMPLE]
    q = s["burst_quarter_k"]
    assert _k(q, "09:30", "09:45") + _k(q, "09:45", "10:30") == _row(s["burst"], TW.W1_BUCKET)["k"]


def test_served_on_the_row_and_in_the_fold():
    _d, x, _sh_ = _sh()
    p = TW.build(WED)
    w1, w2 = _w(p, TW.W1_KEY), _w(p, TW.W2_KEY)
    assert w2["short_text"] == TW.SHORT_TPL % (w2["pct"], w2["start"], w2["end"], w2["multiple"])
    # 2026-12-13: the row holds the pct, its own span and the multiple — NOT the clock share (that is in the fold)
    for frag in (f"{w2['pct']}%", f"{w2['start']}–{w2['end']}", f"{w2['multiple']}×"):
        assert frag in w2["short_text"], frag
    assert f"{w2['clock_pct']}%" not in w2["short_text"]
    for frag in (f"{w2['pct']}%", f"{w2['clock_pct']}%", f"{w2['multiple']}×", x["clock_start"]):
        assert frag in w2["clock_text"], frag
    assert w1["clock_text"] is None and str(x["w1_clock_pct"]) in w1["text"]
    assert w1["short_text"] == TW.SHORT_TPL % (w1["pct"], w1["start"], w1["end"], w1["multiple"])


def test_NEGATIVE_a_share_without_its_multiple_cannot_be_built():
    """2026-12-13: the row's share never prints without its MULTIPLE (the clock share moved to the fold)."""
    d, x, sh = _sh()
    with pytest.raises(TypeError):
        TW.SHORT_TPL % (sh["w2"]["pct"], x["w2_start"], x["w2_end"])
    broken = dict(sh, w2={"pct": sh["w2"]["pct"], "clock_pct": sh["w2"]["clock_pct"]})
    w2 = {"key": TW.W2_KEY, "start": x["w2_start"], "end": x["w2_end"], "label": TW.W2_LABEL, "text": ""}
    with pytest.raises(KeyError):
        TW._window_extra(w2, x, broken, WED.date())


# ── [C2] W1 rest + GG's no-trade span ────────────────────────────────────────────────────────────────────────────────
def test_w1_rest_and_quiet_text():
    _d, x, sh = _sh()
    p = TW.build(WED)
    w1, w2 = _w(p, TW.W1_KEY), _w(p, TW.W2_KEY)
    r = w1["rest"]
    assert (r["start"], r["end"]) == (x["first_end"], x["w1_end"])
    assert r["start_at"] == p["quiet"]["end_at"]
    assert r["short_text"] == TW.REST_SHORT_TPL % (r["pct"], x["first_end"], x["w1_end"], r["multiple"])
    for frag in (f"{sh['first']['pct']}%", f"{sh['first']['multiple']}×", f"{r['pct']}%", f"{r['clock_pct']}%",
                 f"{r['multiple']}×", x["clock_start"], x["clock_end"]):
        assert frag in r["clock_text"], frag
    assert f"{sh['first']['clock_pct']}%" not in r["clock_text"]          # 2026-12-13: first clock share no longer
    assert w1["quiet_text"] == TW.QUIET_UNTIL_TPL % (TW.QUIET_LABEL, x["first_end"])
    assert w2["rest"] is None and w2["quiet_text"] is None
    q = p["quiet"]
    assert (q["key"], q["start"], q["end"], q["label"]) == (TW.QUIET_KEY, x["open"], x["first_end"], TW.QUIET_LABEL)
    assert (q["pct"], q["clock_pct"], q["multiple"]) == tuple(sh["first"].values())


def test_rest_follows_the_no_trade_constant(monkeypatch):
    monkeypatch.setattr(GC, "NO_TRADE_AFTER_OPEN_MIN", 30)
    w1 = _w(TW.build(WED), TW.W1_KEY)
    assert (w1["rest"]["start"], w1["rest"]["end"]) == ("10:00", "10:30")
    assert w1["quiet_text"].endswith("10:00")


def test_NEGATIVE_off_the_slot_grid_drops_rest_and_quiet_shares_only(monkeypatch):
    monkeypatch.setattr(GC, "NO_TRADE_AFTER_OPEN_MIN", 20)
    p = TW.build(WED)
    w1 = _w(p, TW.W1_KEY)
    assert w1["rest"] is None
    assert (p["quiet"]["pct"], p["quiet"]["clock_pct"], p["quiet"]["multiple"]) == (None, None, None)
    assert p["quiet"]["end"] == "09:50" and p["quiet"]["start_at"] and p["quiet"]["end_at"]
    assert w1["quiet_text"].endswith("09:50")
    assert w1["short_text"] == TW.SHORT_TPL % (w1["pct"], w1["start"], w1["end"], w1["multiple"])


def test_NEGATIVE_no_trade_span_covering_the_hour_has_no_rest(monkeypatch):
    monkeypatch.setattr(GC, "NO_TRADE_AFTER_OPEN_MIN", 60)
    x = TW.numbers(_data())
    assert x["first_end"] == x["w1_end"]
    assert _w(TW.build(WED), TW.W1_KEY)["rest"] is None


# ── window fields and key order ──────────────────────────────────────────────────────────────────────────────────────
def test_instants_and_key_order():
    p = TW.build(WED)
    assert list(p)[:10] == LEGACY and list(p)[10:] == ADDITIVE
    for w in p["windows"]:
        assert list(w)[:5] == LEGACY_W and list(w)[5:] == list(TW.WINDOW_EXTRA)
        for k, hhmm in (("start_at", w["start"]), ("end_at", w["end"])):
            t = datetime.fromisoformat(w[k])
            assert t.utcoffset() == ET.utcoffset(datetime(2026, 12, 9, 12))
            assert t.astimezone(ET).date().isoformat() == p["date"] and t.astimezone(ET).strftime("%H:%M") == hhmm
    assert p["windows"][0]["start_at"] == "2026-12-09T09:30:00-05:00"


# ── the next session ─────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("now,nxt,half", [(TUE, "2026-12-09", False), (FRI, "2026-12-14", False),
                                          (SAT, "2026-12-14", False), (EVE, "2026-12-24", True),
                                          (HALF, "2026-12-28", False)])
def test_next_session(now, nxt, half):
    from market_hours import gate as MG
    p = TW.build(now)
    assert p["next"]["date"] == nxt and p["next"]["half_day"] is half
    d, end = now.date() + timedelta(days=1), date.fromisoformat(nxt)
    while d < end:
        assert MG.closed_reason(datetime(d.year, d.month, d.day, 12, tzinfo=ET)) is not None, d
        d += timedelta(days=1)
    assert MG.closed_reason(datetime(end.year, end.month, end.day, 12, tzinfo=ET)) is None
    for w in p["next"]["windows"]:
        assert w["start_at"].startswith(nxt) and w["end_at"].startswith(nxt)
    assert p["next"]["quiet"]["start_at"].startswith(nxt)


def test_next_session_across_dst():
    p = TW.build(DST_FRI)
    assert p["next"]["date"] == "2027-03-15"
    assert p["next"]["windows"][0]["start_at"].endswith("-04:00")
    assert p["windows"][0]["start_at"].endswith("-05:00")


def test_NEGATIVE_today_instants_never_leak_into_next():
    p = TW.build(FRI)
    today = {w[k] for w in p["windows"] for k in ("start_at", "end_at")}
    nxt = {w[k] for w in p["next"]["windows"] for k in ("start_at", "end_at")}
    assert today and nxt and not (today & nxt)


def test_NEGATIVE_half_day_drops_the_second_wave_everywhere():
    for p, block in ((TW.build(HALF), "today"), (TW.build(EVE), "next")):
        b = p if block == "today" else p["next"]
        assert [w["key"] for w in b["windows"]] == [TW.W1_KEY], block
        for w in b["windows"]:
            for k in ("label", "short_text", "clock_text"):
                assert TW.W2_LABEL not in (w[k] or ""), (block, k)
    assert TW.W2_LABEL not in TW.build(HALF)["caveat_text"]


# ── [C6] every additive helper raising leaves the legacy payload intact ──────────────────────────────────────────────
def _boom(*a, **k):
    raise RuntimeError("boom")


_SHARE_FIELDS = ("pct", "clock_pct", "multiple", "short_text", "clock_text", "rest")


@pytest.mark.parametrize("target,now,none_keys,degraded", [
    ("shares", WED, (), ("quiet", "next", "caveat_text")),
    ("_window_extra", WED, ("next",), ("caveat_text",)),
    ("_at", WED, ("quiet", "next"), ("caveat_text",)),
    ("_quiet_for", WED, ("quiet", "next"), ()),
    ("_next_block", WED, ("next",), ()),
    ("_day_text", SAT, ("day_text",), ()),
    ("_caveat_text", WED, ("caveat_text",), ()),
    ("next_market_day", WED, ("next",), ()),
])
def test_NEGATIVE_a_raising_additive_helper_is_none_and_logged(monkeypatch, caplog, target, now, none_keys, degraded):
    """`degraded` = still served, but without the share fields the failed helper fed (never None)."""
    good = json.loads(json.dumps(TW.build(now)))
    TW._load.cache_clear()
    if target == "next_market_day":
        import catalysts.medical.reaction as R
        monkeypatch.setattr(R, "next_market_day", _boom)
    else:
        monkeypatch.setattr(TW, target, _boom)
    with caplog.at_level(logging.WARNING, logger="chart_maps.gajjala.time_windows"):
        p = TW.build(now)
    assert p["state"] == "ok"
    for k in LEGACY:
        if k != "windows":
            assert p[k] == good[k], k
    assert [{k: w[k] for k in LEGACY_W} for w in p["windows"]] == [{k: w[k] for k in LEGACY_W} for w in good["windows"]]
    for k in ADDITIVE:
        if k in none_keys:
            assert p[k] is None, k
        else:
            assert p[k] == good[k] or k in degraded, k
            assert good[k] is None or p[k] is not None, k
    if target in ("_window_extra", "_at"):
        assert all(w[k] is None for w in p["windows"] for k in TW.WINDOW_EXTRA)
    if target == "shares":
        for w in p["windows"]:
            assert all(w[k] is None for k in _SHARE_FIELDS) and w["start_at"] and w["end_at"]
        assert p["quiet"]["pct"] is None and p["quiet"]["start_at"]
        assert p["windows"][0]["quiet_text"] == good["windows"][0]["quiet_text"] is not None      # [twin C3] intact
    if target == "_window_extra":
        assert p["windows"][0]["quiet_text"] is None                                             # [twin C3]
        assert p["quiet"]["label"] == good["quiet"]["label"] and p["quiet"]["end_at"] == good["quiet"]["end_at"]
    assert any("additive" in r.getMessage() and "failed" in r.getMessage() for r in caplog.records)


def test_NEGATIVE_a_non_market_next_day_is_none(monkeypatch):
    import catalysts.medical.reaction as R
    monkeypatch.setattr(R, "next_market_day", lambda d: date(2026, 12, 12))
    p = TW.build(WED)
    assert p["next"] is None and p["state"] == "ok" and p["quiet"] is not None


# ── day_text / caveat / costs / words ────────────────────────────────────────────────────────────────────────────────
def test_day_text():
    from catalysts.medical.reaction import rth_close_time
    assert TW.build(SAT)["day_text"] == TW.CLOSED_DAY_TPL % "weekend"
    assert TW.build(XMAS)["day_text"] == TW.CLOSED_DAY_TPL % "holiday 2026-12-25"
    assert rth_close_time(HALF.date()).strftime("%H:%M") in TW.build(HALF)["day_text"]
    assert TW.build(WED)["day_text"] is None


def test_caveat_text():
    x = TW.numbers(_data())
    for now in (WED, HALF):
        p = TW.build(now)
        c = p["caveat_text"]
        for frag in (f"{x['n_days']:,}", f"{x['symbols']:,}", "UNMEASURED"):
            assert frag in c, frag
        for w in p["windows"]:
            assert f"{w['label']} {w['multiple']}×" in c
        assert c.endswith("×.") and "1×, the less it says: " in c


def test_NEGATIVE_caveat_without_multiples_drops_the_tail_sentence(monkeypatch):
    """shares() raising → no window has a multiple → the multiples sentence is dropped, never `says: .`"""
    x = TW.numbers(_data())
    monkeypatch.setattr(TW, "shares", _boom)
    c = TW.build(WED)["caveat_text"]
    assert c == TW.CAVEAT_TPL % (f"{x['n_days']:,}", f"{x['symbols']:,}")
    assert "says:" not in c and not c.endswith(": .") and c.endswith("(UNMEASURED).")
    assert TW._caveat_text(x, [{"label": "a", "multiple": None}]) == c
    assert TW._caveat_text(x, []) == c


def test_caveat_with_multiples_is_byte_identical_to_the_one_sentence_form():
    """Splitting the template changed nothing when multiples exist (FE fixture unchanged)."""
    x = TW.numbers(_data())
    ws = [{"label": "A", "multiple": 3.5}, {"label": "B", "multiple": None}, {"label": "C", "multiple": 1.2}]
    assert TW._caveat_text(x, ws) == (TW.CAVEAT_TPL % (f"{x['n_days']:,}", f"{x['symbols']:,}")
                                      + " The nearer a multiple is to 1×, the less it says: A 3.5×, C 1.2×.")


def test_cost_text():
    c = TW.build(WED)["cost_text"]
    assert c == TW.COST_TEXT
    for frag in (TW.COST_STUDY_REPORT, "after costs", "provisional"):
        assert frag in c, frag


def test_NEGATIVE_cost_text_carries_no_number():
    c = TW.COST_TEXT.replace(TW.COST_STUDY_REPORT, "")
    assert not re.search(r"\d+(\.\d+)?\s*(%|R\b|pp)", c)


def test_words_and_no_now_at():
    for now in ALL_DAYS:
        p = TW.build(now)
        assert p["words"] == TW.WORDS and p["words"] is not TW.WORDS
        assert "now_at" not in json.dumps(p)


def test_NEGATIVE_wording_on_every_case_day():
    bad = re.compile(r"win rate|winners win|win %|winning %|ideal|always-on", re.I)
    for now in ALL_DAYS:
        p = TW.build(now)
        for s in _strings(p):
            assert not bad.search(s), s
            assert not re.search(r"bounce", s, re.I), s
            assert ADMIN not in s


# ── the fault shape ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_fault_payload_carries_the_new_keys(tmp_path):
    p = TW.build(WED, path=tmp_path / "absent.json")
    assert p["state"] == "fault" and p["windows"] == [] and p["fault_text"] == TW.FAULT_TEXT
    assert list(p)[:10] == LEGACY and list(p)[10:] == ADDITIVE
    assert [p[k] for k in ADDITIVE[:5]] == [None] * 5 and p["words"] == TW.WORDS


def test_read_once():
    TW.build(FRI)
    info = TW._load.cache_info()
    assert info.misses == 1 and info.hits == 0


# ── source guard ─────────────────────────────────────────────────────────────────────────────────────────────────────
NEW_FIGURES = ["19.0", "13.0", "7.1", "2.4", "8.7", "1.8", "1.2"]


def test_NEGATIVE_the_module_types_none_of_the_new_figures():
    from tests.test_gajjala_time_windows_2026_11_24 import _hits
    src = Path(TW.__file__).read_text(encoding="utf-8")
    code = "\n".join(l for l in src.splitlines() if not l.lstrip().startswith("#"))
    code = re.sub(r'""".*?"""', "", code, flags=re.S)
    code = code.replace(TW.COST_STUDY_REPORT, "")
    assert [f for f in NEW_FIGURES if f in code] == []
    assert _hits(code) == []
    assert "2026-11-16" in _hits('x = "2026-11-16"')


# ── [C7] the FE fixture == the real build ────────────────────────────────────────────────────────────────────────────
def _script():
    spec = importlib.util.spec_from_file_location("gg_tw_fixture_2026_12_09", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_fixture_equals_the_real_build():
    mod = _script()
    fx = json.loads(mod.OUT.read_text(encoding="utf-8"))
    assert fx["generated_by"] == mod.GENERATED_BY and "/Users/" not in fx["generated_by"]
    assert "/Users/" not in json.dumps(fx, ensure_ascii=False)
    assert fx["regen"] == mod.REGEN
    assert set(fx["cases"]) == set(mod.CASES) | {mod.FAULT_CASE}
    for name, now in mod.CASES.items():
        assert json.loads(json.dumps(TW.build(now))) == fx["cases"][name], f"fixture stale ({name}) — regenerate: {mod.REGEN}"
    fault = json.loads(json.dumps(TW.build(mod.FAULT_AT, path=mod.FAULT_PATH)))
    assert fault == fx["cases"][mod.FAULT_CASE], f"fixture stale (fault) — regenerate: {mod.REGEN}"
    assert fault["state"] == "fault"


def test_NEGATIVE_a_mutated_fixture_differs():
    mod = _script()
    fx = json.loads(mod.OUT.read_text(encoding="utf-8"))
    bad = json.loads(json.dumps(fx["cases"]["open_day"]))
    bad["windows"][1]["clock_pct"] = 0.0
    assert json.loads(json.dumps(TW.build(mod.CASES["open_day"]))) != bad


def test_NEGATIVE_the_script_refuses_under_the_holiday_override(monkeypatch, tmp_path, capsys):
    mod = _script()
    out = tmp_path / "fx.json"
    monkeypatch.setenv("CHEETAH_IGNORE_HOLIDAY", "1")
    assert mod.main([], out=out) != 0
    assert not out.exists()
    assert mod.REGEN in capsys.readouterr().err
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY")
    assert mod.main([], out=out) == 0 and out.exists()
    assert json.loads(out.read_text(encoding="utf-8")) == json.loads(mod.OUT.read_text(encoding="utf-8"))
