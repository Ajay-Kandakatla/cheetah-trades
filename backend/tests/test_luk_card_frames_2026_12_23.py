"""🥇 Luk strategy charts — the card's other frames, ONE read-only GET (SPEC lukcharts rev 2 §3.3 / §4.1, 2026-12-23).

Ajay 2026-12-23, verbatim: "In LUK can you give me a page like Gajjalas charts. These charts are hard to follow the
trend" · "I need base on strategy.. like for short he said it need to be blow 50 day ma i was see that too with the
correct moving averages on the charts".

`luk.card_frames.build` over a fixture LukStore (FakeColl), synthetic minute days (tests.test_luk_bars.raw_day) and a
synthetic daily frame — no Mongo, no provider. Positives: only the asked frames in FRAME_ORDER, the 🚩 frame-block key
set, the 1-minute bars = GG's tile_payload, the hourly curves = Luk's own frame values, the daily curves = the stored
facts' engine over the SAME frame, the hourly reference AT THE FLUSH [C8], one axis end for the embedded frame [C17],
the hourly-only legend [C5], the route path. NEGATIVES: no carded read → no loader call [C11]; Daily alone → no minute
load; the real minute loader never writes and fetches only the session day [C10]; no level on the 60-min / Daily
frames [C7]; VWAP only on a 🎢 1-minute frame; a failing loader empties only its frames; a raise → `error`; the caches
are bounded and thread-safe.
"""
from __future__ import annotations

import threading
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest

from chart_maps import board
from chart_maps.gajjala import bars as GB
from chart_maps.gajjala import card_frames as GCF
from chart_maps.gajjala import store as GS
from chart_maps.gajjala import tab as GT
from chart_maps.luk import bars as LB
from chart_maps.luk import card_frames as LCF
from chart_maps.luk import charts as LCH
from chart_maps.luk import constants as LC
from chart_maps.luk import daily as LD
from chart_maps.luk import detectors as DT
from chart_maps.luk import short_cards as SCD
from chart_maps.luk import shorts as SH
from chart_maps.luk import store as LS
from chart_maps.luk import tab as LT
from chart_maps.luk.variant import LUK
from tests.test_gajjala_store import FakeColl
from tests.test_luk_bars import raw_day as _raw_day

_RAW: dict = {}


def raw_day(d):
    """tests.test_luk_bars.raw_day, built once per day (a copy served — the builders never see a shared frame)."""
    if d not in _RAW:
        _RAW[d] = _raw_day(d)
    return _RAW[d].copy()

PR, ORH, IDP = LC.SETUPS
PBS, PAS = LC.LUK_SHORT_SETUPS
S = date(2026, 11, 3)                                                   # a Tuesday, a market day


def et(h, m):
    return datetime(S.year, S.month, S.day, h, m, tzinfo=timezone.utc) + timedelta(hours=5)    # EST = UTC−5


LATE = et(17, 0)                                                        # after-hours bars closed → the 20:00 end
MID = et(15, 0)
TOUCH = "2026-11-03 10:40"
FACTS = {"close": 10.0, "ema9": 10.8, "ema21": 11.2, "ema50": 11.3, "ema150": 12.0, "weekly_ema9": 9.0,
         "prev_high": 10.6, "prev_low": 10.1, "prev2_high": 10.9, "prev2_low": 9.8, "as_of": "2026-11-02"}
BARS5 = [{"t": f"2026-11-03 {h}", "o": 10.5, "h": 10.6, "l": 10.4, "c": 10.5, "v": 1000}
         for h in ("09:35", "09:40", "09:45", "09:50", "16:05")]


@pytest.fixture(autouse=True)
def _fresh_caches():
    LCF.clear_caches()
    yield
    LCF.clear_caches()


def _read(setup, state="aplus", touch=TOUCH, entry="2026-11-03 09:42"):
    return {"setup": setup, "state": state, "frame": "1m", "trigger": 10.6, "stop": 10.2, "risk_pct": 3.8,
            "r_usd": 0.4, "entry_bar_t": entry, "facts": {"touch_bar_t": touch}, "criteria": []}


def _doc(sym, setups, facts=None):
    return {"_id": f"{S.isoformat()}|{sym}", "date": S.isoformat(), "symbol": sym, "setups": setups,
            "facts": dict(FACTS if facts is None else facts),
            "tile": {"bars5": list(BARS5), "curves5": [], "vol_avg5": None}}


def _store(long_docs=(), short_docs=()):
    colls = {n: FakeColl() for n in LS.LOGICAL}
    colls[LS.SCREENS_KEY] = FakeColl()
    st = LS.LukStore(colls=colls)
    for d in long_docs:
        colls[GS.READS].docs[d["_id"]] = d
    st.short_reads = lambda session, _d=list(short_docs): [d for d in _d if d.get("date") == session.isoformat()]
    return st


def _daily_df(n=260, with_session_row=True):
    days = pd.bdate_range(end=pd.Timestamp(S) - pd.Timedelta(days=1), periods=n)
    if with_session_row:
        days = days.append(pd.DatetimeIndex([pd.Timestamp(S)]))
    i = np.arange(len(days))
    close = 10 + 0.02 * i + np.sin(i / 7.0)
    return pd.DataFrame({"open": close - 0.1, "high": close + 0.3, "low": close - 0.3, "close": close,
                         "volume": 1e6 + 1000 * i}, index=days)


class Spy:
    def __init__(self, fn):
        self.fn, self.calls = fn, []

    def __call__(self, *a, **k):
        self.calls.append((a, k))
        return self.fn(*a, **k)


def _load_day():
    return Spy(lambda sym, day, force=False, include_premarket=True, include_afterhours=True: raw_day(day))


def _load_daily(df=None):
    frame = _daily_df() if df is None else df
    return Spy(lambda sym, now=None, use_cache=False: frame)


def _F(now=LATE):
    prior, today, _f = LB.load_days("AAA", S, load_day=_load_day())
    return LB.build("AAA", S, now, prior, today)


def _build(sym="AAA", setup=PR, now=LATE, tfs="", store=None, load_day=None, load_daily=None, cache=False):
    st = store or _store([_doc("AAA", {PR: _read(PR)})])
    return LCF.build(sym, setup, now, tfs=tfs, store=st, load_day=load_day or _load_day(),
                     load_daily=load_daily or _load_daily(), cache=cache)


def _frame(out, tf):
    return next(f for f in out["frames"] if f["tf"] == tf)


def _gg_block_keys():
    b = GCF._frame_block("AAA", "5m", {"bars": []}, None, None, None, S, None, LATE, False)
    return set(b), set(b["tile"])


# ── the ask ────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_parse_tfs():
    every = ("1d", "60m", "1m")
    assert LCF.parse_tfs("") == every == LCF.parse_tfs(None) == LCF.parse_tfs("junk,5m") == LCF.parse_tfs(7)
    assert LCF.parse_tfs("1m,1d") == ("1d", "1m") and LCF.parse_tfs(["60m", "60m"]) == ("60m",)
    assert LCF.parse_tfs(" 1d , 5m ") == ("1d",)


# ── positives ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_frames_in_order_with_the_gajjala_block_keys():
    out = _build()
    assert out["state"] == "ok" and out["symbol"] == "AAA" and out["setup"] == PR and out["session"] == "2026-11-03"
    assert [f["tf"] for f in out["frames"]] == ["1d", "60m", "1m"] == out["tfs"]
    keys, tile_keys = _gg_block_keys()
    for f in out["frames"]:
        assert set(f) == keys and set(f["tile"]) - {"ema_overlay"} == tile_keys, f["tf"]   # 2026-12-28: additive key
        assert f["tile"]["bars"] and f["empty_text"] is None and f["stale"] is False
    assert [f["label"] for f in out["frames"]] == ["Daily", "60-min", "1-min"]
    assert set(out) == {"state", "symbol", "setup", "session", "is_today", "as_of_et", "bar_t5", "tfs", "frames",
                        "embedded_lines", "embedded_axis", "legend", "text"}
    assert out["as_of_et"] == "17:00 ET"


def test_one_minute_frame_is_gg_tile_payload_with_frame_labels_levels_and_marks():
    F = _F()
    out = _build()
    f1 = _frame(out, "1m")
    p = GB.tile_payload(F, "1m")
    assert f1["tile"]["bars"] == p["bars"]
    assert [c["label"] for c in f1["tile"]["curves"]] == ["1-min 9 EMA", "1-min 21 EMA"]
    assert [c["values"] for c in f1["tile"]["curves"]] == [c["values"] for c in p["curves"]]
    lines = f1["tile"]["lines"]
    assert lines[:2] == GT._tile_lines(_read(PR))                       # the card's own lines first
    assert {ln["tone"] for ln in lines if ln.get("src") == LCH.SRC} == {"ema9", "ema21"}
    assert f1["tile"]["markers"] == [{"date": "2026-11-03 09:42", "kind": "buy", "label": "A+"},
                                     {"date": TOUCH, "kind": LCH.FLUSH_MARK_KIND}]
    assert f1["axis"]["frame_min"] == 1 and f1["axis"]["from_et"] == "04:00"
    assert f1["as_of_et"] == GT._hhmm(p["bars"][-1]["t"]) + " ET"


def test_the_long_entry_mark_is_the_tab_cards_own():
    d = _doc("AAA", {PR: _read(PR, entry="2026-11-03 09:40")})
    t = LT.tile_of(d, PR, caps={})
    assert t["markers"] == [dict(LCF.LONG_MARKER, date="2026-11-03 09:40")]
    for st in LT.TILE_STATES:
        d2 = _doc("AAA", {PR: _read(PR, state=st, entry="2026-11-03 09:40")})
        assert bool(LT.tile_of(d2, PR, caps={})["markers"]) == (st in LCF.LONG_MARKER_STATES), st


def test_hourly_frame_is_lukss_own_hourly_values():
    F = _F()
    f60 = _frame(_build(tfs="60m"), "60m")
    hf = F.by["60m"]
    assert len(f60["tile"]["bars"]) == len(hf.t) and [b["t"] for b in f60["tile"]["bars"]] == hf.t
    by = {c["tone"]: c for c in f60["tile"]["curves"]}
    assert by["ema9"]["values"] == hf.ema9 and by["ema21"]["values"] == hf.ema21
    assert by["ema9"]["label"] == "hourly 9 EMA" and f60["axis"] is None and f60["tile"]["vol_avg"] is None
    assert len({b["t"][:10] for b in f60["tile"]["bars"]}) == LC.LUK_HOURLY_SESSIONS + 1   # prior sessions + today


def test_daily_frame_curves_equal_the_facts_engine_over_the_same_frame():
    df = _daily_df()
    out = _build(tfs="1d", load_daily=_load_daily(df))
    fd = _frame(out, "1d")
    cut = LD.closed_before(df, S)
    facts = LD.facts_from_frame(cut)
    bars = fd["tile"]["bars"]
    assert len(bars) == min(board.BARS_DEFAULT, len(cut)) and bars[-1]["t"] == cut.index[-1].strftime("%Y-%m-%d")
    assert all(b["t"] < S.isoformat() for b in bars)                     # today's row never drawn
    by = {c["tone"]: c for c in fd["tile"]["curves"]}
    assert [c["label"] for c in fd["tile"]["curves"]] == [f"daily {p} EMA" for p in LD.EMA_SPANS]
    for p in LD.EMA_SPANS:
        assert by[f"ema{p}"]["values"][-1] == pytest.approx(facts[f"ema{p}"], abs=1e-9), p
    slow = max(LD.EMA_SPANS)
    full = cut["close"].ewm(span=slow, adjust=False).mean()
    vals = by[f"ema{slow}"]["values"]
    k = next(i for i, v in enumerate(vals) if v is not None)
    assert k == slow - 1 - (len(cut) - len(bars))                         # the warm-up of the FULL frame, not the window
    assert vals[k] == pytest.approx(float(full.loc[cut.index[len(cut) - len(bars) + k]]))   # computed BEFORE the tail
    assert fd["tile"]["vol_avg"]["period"] == board.VOL_AVG_PERIOD and fd["as_of_et"] == bars[-1]["t"]


def test_C8_hourly_levels_are_the_reference_at_the_flush():
    F = _F()
    at_touch = LB.hourly_ref(F, DT._bar_open(TOUCH, DT.FIVE))
    at_last = LB.hourly_ref(F, DT._bar_open(F.as_of_bar_t["5m"], DT.FIVE))
    assert at_touch["ema9"] != at_last["ema9"]
    out = _build(tfs="1m")
    lv = next(ln for ln in _frame(out, "1m")["tile"]["lines"] if ln.get("src") == LCH.SRC and ln["tone"] == "ema9"
              and "hourly" in ln["label"])
    assert lv["price"] == at_touch["ema9"] and "at the flush" in lv["label"]
    emb = next(ln for ln in out["embedded_lines"] if ln["tone"] == "ema9" and "hourly" in ln["label"])
    assert emb["price"] == at_touch["ema9"]
    st = _store([_doc("AAA", {PR: _read(PR, touch=None)})])
    out2 = _build(tfs="1m", store=st)
    lv2 = next(ln for ln in out2["embedded_lines"] if ln["tone"] == "ema9" and "hourly" in ln["label"])
    assert lv2["price"] == at_last["ema9"] and f"as of {GT._hhmm(at_last['bar_t'])}" in lv2["label"]


def test_C5_legend_holds_only_hourly_items_and_bar_t5_is_the_frame_stamp():
    F = _F()
    out = _build(tfs="1m")
    assert out["legend"] and all(i["key"].startswith("60m_") for i in out["legend"])
    assert out["bar_t5"] == F.as_of_bar_t["5m"]
    short = _build(sym="SSS", setup=PBS, tfs="1m",
                   store=_store(short_docs=[_doc("SSS", {PBS: dict(_read(PBS), side="short")})]))
    assert short["state"] == "ok" and short["legend"] == []


def test_C17_embedded_axis_shares_the_one_minute_end_after_the_close():
    out = _build(tfs="1m", now=LATE)
    ax1 = _frame(out, "1m")["axis"]
    emb = out["embedded_axis"]
    assert emb["to_et"] == ax1["to_et"] == "20:00" and len(emb["x"]) == len(BARS5) and emb["frame_min"] == 5
    out60 = _build(tfs="60m", now=LATE)                                  # 1m not asked → the end from F's minutes
    assert out60["embedded_axis"]["to_et"] == "20:00"
    mid = _build(tfs="1m", now=MID)
    assert mid["embedded_axis"]["to_et"] == _frame(mid, "1m")["axis"]["to_et"] == "16:00"


def test_parabolic_one_minute_frame_carries_the_anchored_vwap():
    st = _store(short_docs=[_doc("SSS", {PAS: dict(_read(PAS), side="short")})])
    out = _build(sym="SSS", setup=PAS, tfs="1m", store=st)
    f1 = _frame(out, "1m")
    vw = [c for c in f1["tile"]["curves"] if c["tone"] == "vwap"]
    assert len(vw) == 1 and vw[0]["label"] == LCH.VWAP_LABEL and len(vw[0]["values"]) == len(f1["tile"]["bars"])
    assert any(v is not None for v in vw[0]["values"])
    assert f1["tile"]["lines"][:2] == SCD.lines(dict(_read(PAS), side="short"))
    assert f1["tile"]["markers"][0] == {"date": "2026-11-03 09:42", "kind": SCD.MARKER_KIND,
                                        "label": SCD.MARKER_LABEL}
    assert any(ln.get("src") == LCH.SRC and "weekly" in ln["label"] for ln in f1["tile"]["lines"])


def test_route_path_is_the_module_path_and_tfs_pass_through(monkeypatch):
    from pathlib import Path
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from chart_maps import api as API
    src = Path(API.__file__).read_text(encoding="utf-8")
    assert f'@router.get("{LCF.API_PATH}")' in src and LCF.API_PATH == "/chart-maps/luk/frames/{symbol}"
    seen = {}

    def fake(symbol, setup, now, *, tfs=None):
        seen.update(symbol=symbol, setup=setup, tfs=tfs)
        return {"state": "bad_symbol" if symbol == "1BAD" else "ok", "x": float("nan")}
    monkeypatch.setattr(LCF, "build", fake)
    app = FastAPI()
    app.include_router(API.router)
    c = TestClient(app)
    r = c.get("/chart-maps/luk/frames/AAA", params={"setup": PR, "tfs": "1d,1m"})
    assert r.status_code == 200 and seen == {"symbol": "AAA", "setup": PR, "tfs": "1d,1m"} and r.json()["x"] is None
    r = c.get("/chart-maps/luk/frames/1BAD", params={"setup": PR})
    assert r.status_code == 404 and r.json() == {"detail": LCF.BAD_SYMBOL_TEXT}


# ── NEGATIVES ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_C11_daily_alone_loads_no_minute():
    ld, dl = _load_day(), _load_daily()
    out = _build(tfs="1d", load_day=ld, load_daily=dl)
    assert ld.calls == [] and len(dl.calls) == 1 and dl.calls[0][1].get("use_cache") is False
    assert out["embedded_lines"] is None and out["embedded_axis"] is None and out["bar_t5"] is None
    assert [f["tf"] for f in out["frames"]] == ["1d"] == out["tfs"] and out["legend"] == []


def test_NEGATIVE_C11_hourly_alone_loads_no_daily_and_no_answer_holds_the_5m_frame():
    ld, dl = _load_day(), _load_daily()
    out = _build(tfs="60m", load_day=ld, load_daily=dl)
    assert dl.calls == [] and ld.calls and out["tfs"] == ["60m"]
    for tfs in ("", "5m", "1d,5m,1m", "60m"):
        assert "5m" not in [f["tf"] for f in _build(tfs=tfs)["frames"]]


@pytest.mark.parametrize("case", ["no_doc", "none_state", "short_only", "long_only"])
def test_NEGATIVE_no_carded_read_no_loader_call(case):
    ld, dl = _load_day(), _load_daily()
    if case == "no_doc":
        st, sym, setup = _store(), "AAA", PR
    elif case == "none_state":
        st, sym, setup = _store([_doc("AAA", {PR: _read(PR, state="none")})]), "AAA", PR
    elif case == "short_only":                                            # a long setup asked of a short-only name
        st, sym, setup = _store(short_docs=[_doc("SSS", {PBS: _read(PBS)})]), "SSS", PR
    else:                                                                 # a short setup asked of a long-only name
        st, sym, setup = _store([_doc("AAA", {PR: _read(PR)})]), "AAA", PBS
    out = LCF.build(sym, setup, LATE, tfs="", store=st, load_day=ld, load_daily=dl, cache=False)
    assert out == {"state": "no_read", "reason": LCF.NO_READ_TEXT.format(sym=sym)}
    assert ld.calls == [] and dl.calls == []


@pytest.mark.parametrize("setup", ["", "junk", None, "aplus"])
def test_NEGATIVE_unknown_setup_is_an_error_with_no_loader_call(setup):
    ld, dl = _load_day(), _load_daily()
    out = LCF.build("AAA", setup, LATE, store=_store([_doc("AAA", {PR: _read(PR)})]), load_day=ld, load_daily=dl,
                    cache=False)
    assert out == {"state": "error", "reason": LCF.BAD_SETUP_TEXT} and ld.calls == [] and dl.calls == []


@pytest.mark.parametrize("sym", ["", "1ABC", "AB C", None, 7, "A$"])
def test_NEGATIVE_junk_symbol(sym):
    assert LCF.build(sym, PR, LATE, store=_store(), cache=False) == {"state": "bad_symbol",
                                                                     "reason": LCF.BAD_SYMBOL_TEXT}


def test_NEGATIVE_C7_no_level_on_the_hourly_or_daily_frame():
    for setup, st in ((PR, _store([_doc("AAA", {PR: _read(PR)})])),
                      (PBS, _store(short_docs=[_doc("AAA", {PBS: _read(PBS)})]))):
        out = _build(setup=setup, store=st)
        for tf in ("60m", "1d"):
            assert not [ln for ln in _frame(out, tf)["tile"]["lines"] if ln.get("src") == LCH.SRC], (setup, tf)


def test_NEGATIVE_vwap_only_on_a_parabolic_one_minute_frame(monkeypatch):
    out = _build(tfs="")
    assert not [c for f in out["frames"] for c in f["tile"]["curves"] if c["tone"] == "vwap"]
    st = _store(short_docs=[_doc("SSS", {PAS: _read(PAS)})])
    pas = _build(sym="SSS", setup=PAS, tfs="", store=st)
    assert [f["tf"] for f in pas["frames"] if any(c["tone"] == "vwap" for c in f["tile"]["curves"])] == ["1m"]
    monkeypatch.setattr(SH, "rth_vwap", lambda F: {})
    none = _build(sym="SSS", setup=PAS, tfs="1m", store=st)
    assert not [c for c in _frame(none, "1m")["tile"]["curves"] if c["tone"] == "vwap"]


def test_NEGATIVE_a_failing_minute_loader_empties_only_the_minute_frames():
    dead = Spy(lambda *a, **k: None)
    out = _build(load_day=dead)
    assert out["state"] == "ok" and dead.calls
    for tf in ("60m", "1m"):
        f = _frame(out, tf)
        assert f["tile"]["bars"] == [] and f["empty_text"] == LCF.EMPTY_TEXT.format(
            label=LCH.option_label(tf), sym="AAA")
    assert _frame(out, "1d")["tile"]["bars"]
    assert out["embedded_lines"] is None and out["legend"] == []
    boom = Spy(lambda *a, **k: (_ for _ in ()).throw(RuntimeError("provider")))
    assert _frame(_build(load_day=boom), "1d")["tile"]["bars"]


def test_NEGATIVE_a_missing_daily_frame_empties_only_the_daily_frame():
    for dl in (Spy(lambda *a, **k: None), Spy(lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x"))),
               _load_daily(_daily_df().iloc[0:0])):
        out = _build(load_daily=dl)
        fd = _frame(out, "1d")
        assert fd["tile"]["bars"] == [] and fd["empty_text"] == "No Daily bars for AAA yet"
        assert _frame(out, "1m")["tile"]["bars"] and _frame(out, "60m")["tile"]["bars"]


def test_NEGATIVE_a_raise_anywhere_is_an_error_never_an_exception(monkeypatch):
    st = _store([_doc("AAA", {PR: _read(PR)})])
    monkeypatch.setattr(st, "get_read", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("mongo")))
    assert LCF.build("AAA", PR, LATE, store=st, cache=False) == {"state": "error",
                                                                "reason": LCF.FAULT_TEXT.format(sym="AAA")}


def test_NEGATIVE_C10_the_real_minute_loader_never_writes_and_fetches_only_the_session_day(monkeypatch):
    from daytrading import data as dt_data
    from sepa import prices

    def _raise(*a, **k):
        raise AssertionError("a write / a house loader was called")
    monkeypatch.setattr(dt_data, "_mongo_put_day", _raise)
    monkeypatch.setattr(dt_data, "load_intraday", _raise)
    monkeypatch.setattr(LD, "fetch_frame", _raise)
    monkeypatch.setattr(prices, "load_prices", _raise)
    from chart_maps.gajjala.context import history_window
    missing = history_window(S, LC.LUK_HOURLY_SESSIONS)[0]             # a cold prior day: never fetched
    gets = Spy(lambda sym, day: None if day == missing else raw_day(day))
    fetch = Spy(lambda sym, a, b: raw_day(a))
    monkeypatch.setattr(dt_data, "_mongo_get_day", gets)
    monkeypatch.setattr(dt_data, "_fetch_massive_minute", fetch)
    monkeypatch.setattr(dt_data, "_today_et", lambda: S)                 # the session IS today
    out = LCF.build("AAA", PR, LATE, tfs="60m,1m", store=_store([_doc("AAA", {PR: _read(PR)})]),
                    load_daily=_load_daily(), cache=False)
    assert out["state"] == "ok" and _frame(out, "1m")["tile"]["bars"]
    assert [c[0][1:] for c in fetch.calls] == [(S, S)]                   # ONE fetch, the session day only
    assert missing not in [c[0][1] for c in fetch.calls]
    assert S not in [c[0][1] for c in gets.calls]                        # today is never read from the cache
    fetch.calls.clear()
    gets.calls.clear()
    monkeypatch.setattr(dt_data, "_today_et", lambda: S + timedelta(days=30))   # a completed session, cache hit
    out2 = LCF.build("AAA", PR, LATE, tfs="1m", store=_store([_doc("AAA", {PR: _read(PR)})]),
                     load_daily=_load_daily(), cache=False)
    assert out2["state"] == "ok" and fetch.calls == [] and S in [c[0][1] for c in gets.calls]


def test_NEGATIVE_the_default_daily_loader_reads_no_cache_and_writes_nothing(monkeypatch):
    from sepa import prices
    df = _daily_df()
    monkeypatch.setattr(prices, "_mongo_get", lambda *a, **k: (_ for _ in ()).throw(AssertionError("cache read")))
    monkeypatch.setattr(prices, "load_prices", lambda *a, **k: (_ for _ in ()).throw(AssertionError("write")))
    monkeypatch.setattr(LD, "fetch_frame", lambda *a, **k: (_ for _ in ()).throw(AssertionError("write")))
    fetched = Spy(lambda symbol, period: df)
    monkeypatch.setattr(prices, "_fetch", fetched)
    st = _store([_doc("AAA", {PR: _read(PR)})])
    out = LCF.build("AAA", PR, LATE, tfs="1d", store=st, load_day=_load_day(), cache=False)
    assert out["state"] == "ok" and _frame(out, "1d")["tile"]["bars"] and len(fetched.calls) == 1


def test_NEGATIVE_cache_reuses_inside_the_ttl_only(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(LCF, "_clock", lambda: clock[0])
    st = _store([_doc("AAA", {PR: _read(PR)})])
    ld, dl = _load_day(), _load_daily()
    a = LCF.build("AAA", PR, LATE, tfs="1d,1m", store=st, load_day=ld, load_daily=dl)
    n_min, n_day = len(ld.calls), len(dl.calls)
    assert n_min and n_day == 1
    b = LCF.build("AAA", PR, LATE, tfs="1d,1m", store=st, load_day=ld, load_daily=dl)
    assert a == b and len(ld.calls) == n_min and len(dl.calls) == 1
    LCF.build("AAA", PR, LATE, tfs="1m", store=st, load_day=ld, load_daily=dl)            # a different entry
    assert len(ld.calls) == 2 * n_min
    clock[0] += LCF.CACHE_TTL_SEC
    LCF.build("AAA", PR, LATE, tfs="1d,1m", store=st, load_day=ld, load_daily=dl)
    assert len(ld.calls) == 3 * n_min and len(dl.calls) == 1                              # the daily frame is per session
    b["frames"].clear()
    assert LCF.build("AAA", PR, LATE, tfs="1d,1m", store=st, load_day=ld, load_daily=dl)["frames"]   # a copy served


def test_NEGATIVE_threads_never_raise_and_the_caches_stay_bounded(monkeypatch):
    monkeypatch.setattr(LCF, "CACHE_MAX", 5)
    syms = [f"T{i:02d}" for i in range(40)]
    st = _store([_doc(s, {PR: _read(PR)}) for s in syms])
    errs = []
    frame = _daily_df(60)

    def work(chunk):
        try:
            for s in chunk:
                out = LCF.build(s, PR, LATE, tfs="1d", store=st, load_day=_load_day(),
                                load_daily=lambda sym, now=None, use_cache=False: frame)
                assert out["state"] == "ok"
        except Exception as exc:                                         # noqa: BLE001
            errs.append(exc)
    ts = [threading.Thread(target=work, args=(syms[i::8],)) for i in range(8)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert errs == []
    assert len(LCF._ANSWERS) <= LCF.CACHE_MAX and len(LCF._DAILY) <= LCF.CACHE_MAX
