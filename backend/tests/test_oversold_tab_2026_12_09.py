"""🪫 Oversold tab (2026-12-09) — chart_maps/oversold_tab + GET /chart-maps/oversold.

Ajay 2026-12-09: "Just display only and also add SOXL in to that list" · "Whole scan universe". Two published rules on
CLOSED daily bars (Wilder RSI-14 < 30; Connors RSI-2 < 10 above the 200-day), one clean frame per name, read order
no_bars -> stale -> price jump -> RSI / tags; held-out names counted and named, never tagged; SOXL pinned; the public
view equals a build that never saw the Long Term seed. Every source is injected — no Mongo, no network, no file write
(except OVERSOLD_WRITE_FIXTURE=1, which rewrites the shared fixture).
"""
from __future__ import annotations

import ast
import asyncio
import copy
import json
import math
import os
import re
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import pytest

from chart_maps import fallen_tab as FAL
from chart_maps import high_beta_tab as HB
from chart_maps import oversold_tab as OT
from sepa import adr as ADR
from sepa import rsi as RSI
from supply_demand import key_levels as KL
from supply_demand import mood as MD

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
FIXTURE = BACKEND / "tests" / "fixtures" / "oversold_served_2026_12_09.json"
SI_BLOCKS = BACKEND / "tests" / "fixtures" / "oversold_si_blocks_2026_12_09.json"
SESSION = date(2026, 12, 9)
PREV = date(2026, 12, 8)
NOW = datetime(2026, 12, 9, 12, 0, tzinfo=KL.ET)
SCAN_TS = datetime(2026, 12, 8, 16, 32, tzinfo=KL.ET).timestamp()
BIG = FAL.GLITCH_RATIO + 1
UNDER = FAL.GLITCH_RATIO - 0.1
BANNED = "b" + "ounce"


# ---------------------------------------------------------------------------
# synthetic inputs
# ---------------------------------------------------------------------------
def _frame(closes, end=PREV, volume=1_000_000.0):
    idx = pd.bdate_range(end=end, periods=len(closes))
    c = [float(x) for x in closes]
    return pd.DataFrame({"open": c, "high": [x * 1.01 if x == x else x for x in c],
                         "low": [x * 0.99 if x == x else x for x in c], "close": c,
                         "volume": [float(volume)] * len(c)}, index=idx)


def fall(n=260, up=1.01, dn=0.985, start=100.0):
    c = [start]
    for i in range(1, n):
        c.append(c[-1] * (up if i % 3 == 0 else dn))
    return c


def rise_dip(n=300, start=50.0):
    c = [start * 1.005 ** i * (0.998 if i % 3 == 0 else 1.0) for i in range(n)]
    return c + [c[-1] * 0.97, c[-1] * 0.97 * 0.97]


def rise(n=260, start=50.0):
    return [start * 1.004 ** i * (0.997 if i % 2 else 1.0) for i in range(n)]


def _srow(sym, *, etf=False, name=None, stage=2, rs=50, sector="Tech"):
    return {"symbol": sym, "name": name or f"{sym} Inc", "is_etf": etf, "stage": {"stage": stage, "label": "x"},
            "rs_rank": rs, "sector": sector}


def _scan(rows=(), skips=(), ts=SCAN_TS):
    return {"generated_at": ts, "all_results": [r if isinstance(r, dict) else _srow(r) for r in rows],
            "permanent_failures": [{"symbol": s, "attempt": 0, "skipped": True,
                                    "error": "below institutional liquidity floor (cached research)"} for s in skips]}


def _seed(cats):
    return {"saved_on": "2026-11-12",
            "categories": [{"key": k, "label": lab, "names": list(names)} for k, lab, names in cats]}


EMPTY_SEED = {"categories": []}


def _frozen(sym, **over):
    """A deep COPY of one frozen live 🩳 block (tests/fixtures/oversold_si_blocks_2026_12_09.json), fields overridden."""
    b = copy.deepcopy(json.loads(SI_BLOCKS.read_text(encoding="utf-8"))["blocks"][sym])
    b.update(over)
    return b


def _build(scan=None, frames=None, seed=None, growth=None, etfs=(), session=SESSION, calls=None, si=None,
           today=SESSION):
    """`si` = the 🩳 blocks the injected reader answers (a dict, a callable, or None = an UNREAD read — the default)."""
    frames = frames or {}

    def _ff(syms):
        if calls is not None:
            calls.append(list(syms))
        return {s: frames[s] for s in syms if s in frames}
    return OT.build(session, scan_fn=lambda: scan, frames_fn=_ff,
                    seed_fn=(seed if callable(seed) else (lambda: seed if seed is not None else EMPTY_SEED)),
                    growth_fn=lambda: growth or {"rows": [], "built_at": None}, etf_fn=lambda: set(etfs),
                    si_fn=(si if callable(si) else (lambda syms, today: si)), today=today)


def _syms(v):
    return [r["symbol"] for r in v["rows"]]


def _unread(v):
    return {u["symbol"]: u for u in v["unread"]}


def _strings(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for k, v in o.items():
            yield str(k)
            yield from _strings(v)
    elif isinstance(o, (list, tuple)):
        for v in o:
            yield from _strings(v)


@pytest.fixture(autouse=True)
def _fresh_memo(monkeypatch):
    monkeypatch.setattr(OT, "_memo", {})
    monkeypatch.setattr(OT, "_warming", set())
    monkeypatch.setattr(OT, "_failures", {})


# ---------------------------------------------------------------------------
# 1. constants
# ---------------------------------------------------------------------------
def test_01_constants_pinned():
    from supply_demand import explosive as EX
    assert OT.WILDER_PERIOD == MD.RSI_PERIOD == 14
    assert OT.WILDER_OVERSOLD == 30.0 and OT.CONNORS_PERIOD == 2 and OT.CONNORS_OVERSOLD == 10.0
    assert OT.CONNORS_TREND_SMA == 200 and OT.CONNORS_EXIT_SMA == 5
    assert OT.PINNED == ("SOXL",)
    assert OT.TAB_LABEL == "\U0001FAAB Oversold" and OT.TAB_KEY == "oversold" and OT.API_PATH == "/chart-maps/oversold"
    assert OT.GLITCH_RATIO is FAL.GLITCH_RATIO and OT.YEAR_BARS is FAL.YEAR_BARS
    assert OT.UNREAD_LINES_MAX == FAL.SUSPECT_LINES_MAX
    assert OT.MEMO_TTL_SEC == FAL.MEMO_TTL_SEC and OT.FAIL_RETRY_SEC == FAL.FAIL_RETRY_SEC
    feat = [f for f in EX.MEASURED["per_feature"] if f["name"] == "rsi14_pre"][0]
    assert set(OT.CONDITION_WORDS) == set(feat["top"]["conditions"])
    assert any(getattr(r, "path", None) == OT.API_PATH for r in __import__("chart_maps.api").api.router.routes)


# ---------------------------------------------------------------------------
# 2-4. tags, short series, flat
# ---------------------------------------------------------------------------
def test_02_tags_and_boundaries(monkeypatch):
    r = OT.read_one("dn", _frame(fall()), SESSION)
    assert r["state"] == "ok" and r["tags"] == ["wilder"] and r["rsi14"] < 30 and r["above_200"] is False
    r = OT.read_one("cn", _frame(rise_dip()), SESSION)
    assert r["tags"] == ["connors"] and r["rsi14"] >= 30 and r["rsi2"] < 10 and r["above_200"] is True

    def _engine(vals):
        return lambda prices, period: vals[period]
    up = _frame(rise())
    for v14, v2, want in ((30.00, 10.00, []), (29.99, 9.99, ["wilder", "connors"]), (30.0, 9.99, ["connors"]),
                          (29.99, 10.0, ["wilder"])):
        monkeypatch.setattr(RSI, "rsi_wilder", _engine({14: v14, 2: v2}))
        assert OT.read_one("x", up, SESSION)["tags"] == want, (v14, v2)
    monkeypatch.setattr(RSI, "rsi_wilder", _engine({14: 50.0, 2: 1.0}))
    flat = OT.read_one("f", _frame([20.0] * 250), SESSION)
    assert flat["sma200"] == 20.0 and flat["close"] == 20.0 and flat["above_200"] is False
    assert "connors" not in flat["tags"]


def test_03_NEGATIVE_under_15_bars_reads_none_not_zero():
    r = OT.read_one("t", _frame(fall(n=14)), SESSION)
    assert r["state"] == "ok" and r["rsi14"] is None and r["tags"] == []
    assert r["rsi2"] is not None
    assert json.loads(json.dumps(r))["rsi14"] is None


def test_04_NEGATIVE_flat_prices_read_100_no_tag():
    r = OT.read_one("f", _frame([12.5] * 260), SESSION)
    assert r["rsi14"] == 100.0 and r["rsi2"] == 100.0 and r["tags"] == [] and r["state"] == "ok"


# ---------------------------------------------------------------------------
# 5-6. one clean frame, closed bars only
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("bad", [0.0, float("nan")])
def test_05_NEGATIVE_bad_last_close_reads_the_last_good_bar(bad):
    c = fall(n=260) + [bad]
    df = _frame(c)                                         # bad bar dated 12-08, last good bar 12-07
    r = OT.read_one("b", df, SESSION)
    assert r["as_of"] == "2026-12-07" and r["close"] == round(c[-2], 4) and r["n_bars"] == 260
    assert r["state"] == "stale" and r["tags"] == [] and r["rsi14"] is None


def test_05b_NEGATIVE_nan_inside_the_window_and_liquidity_spy(monkeypatch):
    c = rise_dip()
    c[-50] = float("nan")
    seen = []
    real = ADR.liquidity_check

    def _spy(df, *a, **k):
        seen.append((len(df), bool(df["close"].isna().any())))
        return real(df, *a, **k)
    monkeypatch.setattr(ADR, "liquidity_check", _spy)
    r = OT.read_one("n", _frame(c), SESSION)
    assert r["state"] == "ok" and r["sma200"] is not None and "connors" in r["tags"]
    assert r["n_bars"] == len(c) - 1 and seen == [(len(c) - 1, False)]
    allbad = OT.read_one("z", _frame([0.0, float("nan"), -1.0]), SESSION)
    assert allbad["state"] == "no_bars" and allbad["note"] == "no bars" and allbad["close"] is None
    v = OT.view(_build(_scan(["N"]), {"N": _frame(c)}))
    json.dumps(v, allow_nan=False)


def test_06_NEGATIVE_a_bar_dated_the_session_is_never_read():
    c = fall(n=261)
    with_today = _frame(c, end=SESSION)
    without = _frame(c[:-1], end=PREV)
    a, b = OT.read_one("x", with_today, SESSION), OT.read_one("x", without, SESSION)
    assert a["as_of"] == PREV.isoformat() and a["rsi14"] == b["rsi14"] and a["rsi2"] == b["rsi2"]
    assert a["n_bars"] == 260


# ---------------------------------------------------------------------------
# 7-8. stale, short history
# ---------------------------------------------------------------------------
def test_07_NEGATIVE_stale_is_held_out_named_and_counted():
    end = pd.bdate_range(end=PREV, periods=11)[0].date()
    c = fall(dn=0.98)
    assert RSI.rsi_wilder(c, 14) < 30
    entry = _build(_scan(["OLD", "NOW"]), {"OLD": _frame(c, end=end), "NOW": _frame(c, end=PREV)})
    v = OT.view(entry)
    assert "OLD" not in _syms(v) and "NOW" in _syms(v)
    u = _unread(v)["OLD"]
    assert u["state"] == "stale" and u["reason"] == f"last bar {end.isoformat()}"
    assert v["counts"]["stale"] == 1
    old = OT.read_one("OLD", _frame(c, end=end), SESSION)
    assert old["tags"] == [] and old["rsi14"] is None
    now_row = [r for r in v["rows"] if r["symbol"] == "NOW"][0]
    assert now_row["as_of"] == KL.prev_market_day(SESSION).isoformat() and now_row["tags"] == ["wilder"]
    soxl = OT.view(_build(_scan(["NOW"]), {"NOW": _frame(c), "SOXL": _frame(c, end=end)}, etfs={"SOXL"}))
    row = [r for r in soxl["rows"] if r["symbol"] == "SOXL"][0]
    assert row["state"] == "stale" and row["tags"] == [] and row["pinned"] and row["rsi14"] is None
    assert row["note"] == f"last bar {end.isoformat()}"


def test_08_NEGATIVE_under_200_bars_never_connors(monkeypatch):
    monkeypatch.setattr(RSI, "rsi_wilder", lambda prices, period: {14: 50.0, 2: 1.0}[period])
    r = OT.read_one("y", _frame(rise(n=150)), SESSION)
    assert r["sma200"] is None and r["above_200"] is None and r["tags"] == []
    v = OT.view(_build(_scan(["Y"]), {"Y": _frame(rise(n=150))}))
    assert v["counts"]["short_200"] == 1 and v["counts"]["read"] == 1


# ---------------------------------------------------------------------------
# 9. price jump
# ---------------------------------------------------------------------------
def _stepped(c, back, factor):
    c = list(c)
    for i in range(len(c) - back, len(c)):
        c[i] = c[i] * factor
    return c


def test_09a_NEGATIVE_down_jump_held_out_and_named():
    c = _stepped(fall(), 47, 1.0 / BIG)
    assert RSI.rsi_wilder(c, 14) < 30
    v = OT.view(_build(_scan(["JMP", "OK"]), {"JMP": _frame(c), "OK": _frame(fall())}))
    rd = OT.read_one("JMP", _frame(c), SESSION)
    assert rd["state"] == "suspect" and rd["tags"] == [] and rd["rsi14"] is None
    assert "JMP" not in _syms(v)
    assert _unread(v)["JMP"]["reason"] == OT.jump_text(rd["suspect"]) == rd["note"]
    assert v["counts"]["suspect"] == 1


def test_09b_NEGATIVE_up_jump_is_named_not_silently_unlisted():
    c = _stepped(fall(), 47, BIG)
    assert RSI.rsi_wilder(c[-46:], 14) < 30
    v = OT.view(_build(_scan(["UPJ", "OK"]), {"UPJ": _frame(c), "OK": _frame(fall())}))
    assert "UPJ" not in _syms(v) and _unread(v)["UPJ"]["state"] == "suspect"


def test_09c_jump_older_than_the_window_reads_ok():
    c = _stepped(fall(n=300), FAL.YEAR_BARS + 5, 1.0 / BIG)
    r = OT.read_one("old", _frame(c), SESSION)
    assert r["state"] == "ok" and "wilder" in r["tags"]


def test_09d_guard_is_the_price_layer_not_a_retyped_number():
    under = [100.0] * 100 + [100.0 / UNDER] * 100
    exact = [100.0] * 100 + [100.0 / FAL.GLITCH_RATIO] * 100
    assert OT.read_one("u", _frame(under), SESSION)["state"] == "ok"
    assert OT.read_one("e", _frame(exact), SESSION)["state"] == "suspect"


def test_09e_suspect_runs_on_every_readable_frame_not_only_listed(monkeypatch):
    calls = []
    real = FAL._suspect

    def _spy(df):
        calls.append(len(df))
        return real(df)
    monkeypatch.setattr(FAL, "_suspect", _spy)
    end = pd.bdate_range(end=PREV, periods=11)[0].date()
    frames = {"A": _frame(fall()), "B": _frame(rise()), "C": _frame(rise()), "D": _frame(fall(), end=end)}
    v = OT.view(_build(_scan(["A", "B", "C", "D", "E"]), frames))
    assert len(calls) == 3                                   # A, B, C — not the stale D, not the missing E
    assert v["counts"]["listed"] == 2 and _syms(v) == ["SOXL", "A"]     # A tagged + the pinned SOXL (no frame)


def test_09f_stale_and_jumped_reads_stale():
    end = pd.bdate_range(end=PREV, periods=11)[0].date()
    r = OT.read_one("sj", _frame(_stepped(fall(), 47, 1.0 / BIG), end=end), SESSION)
    assert r["state"] == "stale"


# ---------------------------------------------------------------------------
# 10. SOXL
# ---------------------------------------------------------------------------
def test_10_soxl_is_always_a_row():
    v = OT.view(_build(_scan(["A"]), {"A": _frame(fall())}, etfs={"SOXL"}))
    row = [r for r in v["rows"] if r["symbol"] == "SOXL"][0]
    assert row["state"] == "no_bars" and row["note"] == "no bars" and row["pinned"] and row["cohorts"] == ["added"]
    assert row["rsi14"] is None and row["close"] is None
    assert _unread(v)["SOXL"]["state"] == "no_bars"
    v2 = OT.view(_build(_scan(["A"]), {"A": _frame(fall()), "SOXL": _frame(rise())}, etfs={"SOXL"}))
    row = [r for r in v2["rows"] if r["symbol"] == "SOXL"][0]
    assert row["tags"] == [] and row["is_etf"] is True and row["state"] == "ok"
    assert v2["counts"]["hidden_etfs"] == 0 and v2["counts"]["etfs_shown"] == 1
    assert "SOXL" not in _unread(v2)


# ---------------------------------------------------------------------------
# 11. cohorts
# ---------------------------------------------------------------------------
def test_11_cohorts_and_seed_labels():
    seed = _seed([("s2_growth", "\U0001F680 Stage 2 growth leaders", ["LTS", {"sym": "LTO", "name": "SEEDNAME"}]),
                  ("pankaj", "\U0001F9ED Pankaj's long-term list", [{"sym": "LTS", "name": "SEEDNAME"}])])
    frames = {s: _frame(fall()) for s in ("LTS", "LTO", "EXP", "SCN")}
    v = OT.view(_build(_scan(["LTS", "EXP", "SCN"]), frames, seed=seed,
                       growth={"rows": [{"symbol": "EXP"}], "built_at": datetime(2026, 12, 7)}),
                include_long_term=True)
    by = {r["symbol"]: r for r in v["rows"]}
    assert by["LTS"]["cohorts"] == ["long_term", "scan"]
    assert by["LTS"]["lt_lists"] == ["\U0001F680 Stage 2 growth leaders", "\U0001F9ED Pankaj's long-term list"]
    assert by["LTO"]["cohorts"] == ["long_term"] and by["LTO"]["in_scan"] == "no" and by["LTO"]["name"] is None
    assert by["EXP"]["cohorts"] == ["explosive", "scan"] and "lt_lists" not in by["EXP"]
    assert by["SCN"]["cohorts"] == ["scan"] and by["SCN"]["in_scan"] == "row"
    assert "SEEDNAME" not in json.dumps(v)
    keys = [c["key"] for c in v["cohorts"]]
    assert keys == ["long_term", "explosive", "added", "scan"]
    sk = OT.view(_build(_scan(["A"], skips=["THIN"]), {"A": _frame(rise()), "THIN": _frame(fall(), volume=100)}))
    thin = [r for r in sk["rows"] if r["symbol"] == "THIN"][0]
    assert thin["in_scan"] == "skipped" and thin["scan_note"].startswith("below institutional") and thin["stage"] is None


# ---------------------------------------------------------------------------
# 12. privacy
# ---------------------------------------------------------------------------
def _privacy_inputs():
    seed = _seed([("s2_growth", "\U0001F680 Stage 2 growth leaders", ["LOWX", "LTETF", "LTONLY", "LTNB", "LTEX",
                                                                    "LTJ"])])
    frames = {"LOWX": _frame(fall(dn=0.97)), "LTETF": _frame(fall()), "LTONLY": _frame(fall()),
              "LTEX": _frame(fall(dn=0.98)), "LTJ": _frame(_stepped(fall(), 47, 1.0 / BIG)),
              "AAA": _frame(fall(up=1.012, dn=0.988)), "BBB": _frame(fall()), "SOXL": _frame(rise())}
    scan = _scan(["LOWX", _srow("LTETF", etf=True), "LTJ", "AAA", "BBB", _srow("SOXL", etf=True)])
    growth = {"rows": [{"symbol": "LTEX"}], "built_at": "2026-12-06T00:00:00+00:00"}
    return seed, frames, scan, growth


SERVED_KEYS = ("rows", "counts", "cohorts", "unread", "headline", "lines", "si_view")


def test_12a_NEGATIVE_public_view_carries_no_long_term():
    seed, frames, scan, growth = _privacy_inputs()
    entry = _build(scan, frames, seed=seed, growth=growth)
    txt = json.dumps(OT.view(entry))
    assert "long_term" not in txt and "lt_lists" not in txt and "LTONLY" not in txt and "Stage 2 growth" not in txt
    from long_term_list.seed import SeedChanged

    def _bad():
        raise SeedChanged("seed sha256 deadbeef is not the pinned cafe")
    bad = OT.view(_build(scan, frames, seed=_bad, growth=growth), include_long_term=True)
    lt = [c for c in bad["cohorts"] if c["key"] == "long_term"][0]
    assert lt["state"] == "unreadable" and lt["names"] == 0 and bad["status"] == "ready"


def test_12b_NEGATIVE_public_view_equals_an_empty_seed_build():
    seed, frames, scan, growth = _privacy_inputs()
    with_seed = OT.view(_build(scan, frames, seed=seed, growth=growth))
    no_seed = OT.view(_build(scan, frames, seed=EMPTY_SEED, growth=growth))
    for k in SERVED_KEYS:
        assert with_seed[k] == no_seed[k], k
    assert _syms(with_seed)[0] == "LTEX"                      # the lowest-RSI Long Term name is not lifted


def test_12c_owner_view_lists_first_and_keeps_the_long_term_etf():
    seed, frames, scan, growth = _privacy_inputs()
    entry = _build(scan, frames, seed=seed, growth=growth)
    own, pub = OT.view(entry, include_long_term=True), OT.view(entry)
    assert _syms(own)[0] == "LOWX"
    assert "LTETF" in _syms(own) and "LTETF" not in _syms(pub)
    co, cp = own["counts"], pub["counts"]
    assert co["universe"] - cp["universe"] == 2               # LTONLY + LTNB
    assert co["no_bars"] - cp["no_bars"] == 1 and co["read"] - cp["read"] == 1
    assert cp["hidden_etfs"] - co["hidden_etfs"] == 1
    assert co["listed"] - cp["listed"] == 2                   # LTONLY + the kept LTETF
    assert "LTNB" in _unread(own) and "LTNB" not in _unread(pub)


def test_12d_NEGATIVE_long_term_label_never_in_public_strings(monkeypatch):
    seed, frames, scan, growth = _privacy_inputs()
    entry = _build(scan, frames, seed=seed, growth=growth)
    label = OT.COHORT_LABELS["long_term"]
    own = OT.view(entry, include_long_term=True)
    assert label in own["lines"]["order"]                     # the owner line does name it
    monkeypatch.setattr(FAL, "_scan_key", lambda: "k1")
    monkeypatch.setattr(OT, "_spawn", lambda target, name: None)
    public = [OT.view(entry), OT.view(entry, include_etfs=True), OT.served(now=NOW),
              OT.lines_block(OT._zero_counts(), include_long_term=False, expected_as_of=PREV.isoformat(),
                             scan_ahead=False, scan_as_of=None)]
    for p in public:
        for s in _strings(p):
            assert label not in s and "Long Term" not in s, s
    order = OT.view(entry)["lines"]["order"]
    assert OT.COHORT_LABELS["explosive"] + " → " + OT.COHORT_LABELS["added"] in order


def test_12e_NEGATIVE_unread_cap_scan_only_per_state_list_names_never_capped():
    old = pd.bdate_range(end=PREV, periods=11)[0].date()
    cap = OT.UNREAD_LINES_MAX
    scan_only = [f"AS{i:03d}" for i in range(cap + 3)]
    lists = ["ZZEX1", "ZZEX2"]                                # sort after every scan-only name
    frames = {s: _frame(fall(), end=old) for s in scan_only + lists}
    frames["SOXL"] = _frame(rise())
    v = OT.view(_build(_scan(scan_only + [_srow("SOXL", etf=True)]), frames,
                       growth={"rows": [{"symbol": s} for s in lists], "built_at": "2026-12-06T00:00:00+00:00"},
                       etfs={"SOXL"}))
    u = _unread(v)
    assert all(u[s]["state"] == "stale" and "explosive" in u[s]["cohorts"] for s in lists)
    named_scan = [s for s in scan_only if s in u]
    assert named_scan == scan_only[:cap]                      # first `cap` A to Z, the rest unnamed
    assert len(v["unread"]) == cap + len(lists)
    assert v["counts"]["unread_unnamed"] == 3
    assert v["counts"]["stale"] == cap + 3 + len(lists)       # counts stay whole
    assert [x["symbol"] for x in v["unread"]][:len(lists)] == lists   # his lists first
    under = OT.view(_build(_scan(scan_only[:cap]), {s: frames[s] for s in scan_only[:cap]}))
    assert under["counts"]["unread_unnamed"] == 0 and len([x for x in under["unread"] if x["state"] == "stale"]) == cap


# ---------------------------------------------------------------------------
# 13-14. ETFs, liquidity, order
# ---------------------------------------------------------------------------
def test_13_etfs_hidden_by_default_and_liquidity_never_zero():
    frames = {"ETFX": _frame(fall()), "STK": _frame(fall()), "YNG": _frame(fall(n=40)),
              "THN": _frame(fall(), volume=100.0), "SOXL": _frame(rise())}
    entry = _build(_scan([_srow("ETFX", etf=True), "STK", "YNG", "THN"]), frames, etfs={"SOXL"})
    v = OT.view(entry)
    assert "ETFX" not in _syms(v) and v["counts"]["hidden_etfs"] == 1
    assert "ETFX" in _syms(OT.view(entry, include_etfs=True))
    yng = [r for r in v["rows"] if r["symbol"] == "YNG"][0]
    assert yng["liquid"] is None and yng["avg_dollar_vol"] is None and "wilder" in yng["tags"]
    thn = [r for r in v["rows"] if r["symbol"] == "THN"][0]
    assert thn["liquid"] is False and thn["avg_dollar_vol"] > 0
    assert v["counts"]["thin"] == 1 and v["counts"]["liquid"] == 2   # STK + SOXL; YNG is neither


@pytest.mark.parametrize("bad", ["nan_volume", "no_volume_column"])
def test_13b_NEGATIVE_bad_volume_frame_reads_unknown_liquidity_never_errors_the_tab(bad):
    f = _frame(fall(), volume=float("nan"))
    if bad == "no_volume_column":
        f = f.drop(columns=["volume"])
    with pytest.raises((ValueError, KeyError)):          # the engine itself still raises on this frame
        ADR.liquidity_check(f)
    r = OT.read_one("BADV", f, SESSION)
    assert r["state"] == "ok" and "wilder" in r["tags"] and r["rsi14"] is not None
    assert r["liquid"] is None and r["avg_dollar_vol"] is None
    entry = _build(_scan(["BADV", "STK"]), {"BADV": f, "STK": _frame(fall())})
    v = OT.view(entry)
    json.dumps(v, allow_nan=False)
    by = {row["symbol"]: row for row in v["rows"]}
    assert set(by) >= {"BADV", "STK"}
    assert by["BADV"]["liquid"] is None and by["BADV"]["avg_dollar_vol"] is None
    assert by["STK"]["liquid"] is True and by["STK"]["avg_dollar_vol"] > 0
    assert v["counts"]["thin"] == 0 and v["counts"]["liquid"] == 1   # BADV is neither thin nor liquid


def test_13c_NEGATIVE_any_liquidity_engine_exception_reads_none(monkeypatch):
    def _boom(df, *a, **k):
        raise RuntimeError("engine down")
    monkeypatch.setattr(ADR, "liquidity_check", _boom)
    r = OT.read_one("n", _frame(fall()), SESSION)
    assert r["state"] == "ok" and r["liquid"] is None and r["avg_dollar_vol"] is None and "wilder" in r["tags"]


def test_14_order_lists_first_then_lowest_rsi_none_last_ties_a_to_z():
    def r(sym, coh, rsi):
        return {"symbol": sym, "cohorts": coh, "rsi14": rsi, "is_etf": False, "pinned": False, "tags": ["wilder"],
                "liquid": True, "lt_lists": None}
    entry = {"session_iso": SESSION.isoformat(), "scan_meta": {}, "cohort_meta": {}, "reads": [], "held": [],
             "rows": [r("ZZ", ("scan",), 10.0), r("AA", ("scan",), 10.0), r("LO", ("scan",), 2.0),
                      r("EX", ("explosive", "scan"), 29.0), r("NN", ("added",), None), r("AD", ("added",), 25.0),
                      r("LT", ("long_term", "scan"), 28.0)]}
    assert _syms(OT.view(entry, include_long_term=True)) == ["LT", "EX", "AD", "NN", "LO", "AA", "ZZ"]
    assert _syms(OT.view(copy.deepcopy({**entry, "_views": {}}))) == ["EX", "AD", "NN", "LO", "AA", "ZZ", "LT"]


# ---------------------------------------------------------------------------
# 15. memo
# ---------------------------------------------------------------------------
def _patch_sources(monkeypatch, scan, frames, calls=None, seed=EMPTY_SEED, si=None):
    def _ff(syms):
        if calls is not None:
            calls.append(list(syms))
        return {s: frames[s] for s in syms if s in frames}
    monkeypatch.setattr(OT, "_si_source", si if callable(si) else (lambda syms, today: si))
    monkeypatch.setattr(OT, "_scan_source", lambda: scan)
    monkeypatch.setattr(OT, "_frames_source", _ff)
    monkeypatch.setattr(OT, "_seed_source", lambda: seed)
    monkeypatch.setattr(OT, "_growth_source", lambda: {"rows": [], "built_at": None})
    monkeypatch.setattr(OT, "_etf_source", lambda: {"SOXL"})


def test_15a_one_frames_pass_per_key(monkeypatch):
    calls, spawned = [], []
    _patch_sources(monkeypatch, _scan(["A"]), {"A": _frame(fall())}, calls)
    monkeypatch.setattr(FAL, "_scan_key", lambda: "k1")
    monkeypatch.setattr(OT, "_spawn", lambda target, name: (spawned.append(name), target()))
    p1 = OT.served(now=NOW)
    n = len(calls)
    p2 = OT.served(now=NOW)
    assert p1["status"] == p2["status"] == "ready" and len(calls) == n and len(spawned) == 1
    assert _syms(p1) == _syms(p2)


def test_15b_new_scan_key_serves_the_held_entry_with_one_spawn(monkeypatch):
    key = {"k": "k1"}
    _patch_sources(monkeypatch, _scan(["A"]), {"A": _frame(fall())})
    monkeypatch.setattr(FAL, "_scan_key", lambda: key["k"])
    OT.cached_or_warm(now=NOW, sync=True)
    old_rows = _syms(OT.served(now=NOW))
    pending = []
    monkeypatch.setattr(OT, "_spawn", lambda target, name: pending.append(target))
    _patch_sources(monkeypatch, _scan(["A", "B"]), {"A": _frame(fall()), "B": _frame(fall(dn=0.98))})
    key["k"] = "k2"
    outs = [OT.served(now=NOW) for _ in range(5)]
    assert all(o["status"] == "ready" and o["stale_scan"] is True and _syms(o) == old_rows for o in outs)
    assert len(pending) == 1
    pending[0]()
    assert len(OT._memo) == 1 and list(OT._memo)[0] == (SESSION.isoformat(), "k2")
    fresh = OT.served(now=NOW)
    assert fresh["stale_scan"] is False and "B" in _syms(fresh)


def test_15c_NEGATIVE_new_session_never_serves_the_older_one(monkeypatch):
    _patch_sources(monkeypatch, _scan(["A"]), {"A": _frame(fall())})
    monkeypatch.setattr(FAL, "_scan_key", lambda: "k1")
    OT.cached_or_warm(now=NOW, sync=True)
    pending = []
    monkeypatch.setattr(OT, "_spawn", lambda target, name: pending.append(target))
    later = datetime(2026, 12, 10, 12, 0, tzinfo=KL.ET)
    _patch_sources(monkeypatch, _scan(["A"]), {"A": _frame(fall() + [10.0], end=date(2026, 12, 9))})
    p = OT.served(now=later)
    assert p["status"] == "warming" and p["rows"] == [] and p["retry_sec"] == OT.WARM_RETRY_SEC
    pending[0]()
    assert list(OT._memo) == [("2026-12-10", "k1")]
    with OT._lock:
        assert OT._store(("2026-12-09", "k9"), {"built_ts": 1}) is False
    assert list(OT._memo) == [("2026-12-10", "k1")]


def test_15d_NEGATIVE_failed_build_errors_no_memo_no_second_spawn(monkeypatch):
    spawned = []
    monkeypatch.setattr(FAL, "_scan_key", lambda: "k1")

    def _boom(session, **k):
        raise RuntimeError("frames down")
    monkeypatch.setattr(OT, "build", _boom)
    monkeypatch.setattr(OT, "_spawn", lambda target, name: (spawned.append(name), target()))
    p = OT.served(now=NOW)
    assert p["status"] == "error" and p["reason"] == "frames down" and p["rows"] == []
    assert OT._memo == {}
    OT.served(now=NOW)
    assert len(spawned) == 1


def test_15e_failed_rebuild_keeps_serving_the_held_entry(monkeypatch):
    _patch_sources(monkeypatch, _scan(["A"]), {"A": _frame(fall())})
    monkeypatch.setattr(FAL, "_scan_key", lambda: "k1")
    OT.cached_or_warm(now=NOW, sync=True)
    monkeypatch.setattr(FAL, "_scan_key", lambda: "k2")

    def _boom(session, **k):
        raise RuntimeError("down")
    monkeypatch.setattr(OT, "build", _boom)
    monkeypatch.setattr(OT, "_spawn", lambda target, name: target())
    p = OT.served(now=NOW)
    assert p["status"] == "ready" and p["stale_scan"] is True and "A" in _syms(p)


def test_15f_NEGATIVE_zero_frames_raise_and_are_not_memoised(monkeypatch):
    _patch_sources(monkeypatch, _scan(["A", "B"]), {})
    monkeypatch.setattr(FAL, "_scan_key", lambda: "k1")
    with pytest.raises(RuntimeError):
        OT.cached_or_warm(now=NOW, sync=True)
    assert OT._memo == {}


def test_15g_cold_non_sync_is_warming(monkeypatch):
    monkeypatch.setattr(FAL, "_scan_key", lambda: "k1")
    monkeypatch.setattr(OT, "_spawn", lambda target, name: None)
    p = OT.served(now=NOW)
    assert p["status"] == "warming" and p["retry_sec"] == OT.WARM_RETRY_SEC and p["rows"] == []
    json.dumps(p, allow_nan=False)


# ---------------------------------------------------------------------------
# 16. measured
# ---------------------------------------------------------------------------
def test_16a_measured_reads_the_artefact():
    from supply_demand import explosive as EX
    js = json.loads((BACKEND / "scripts" / "explosive_measured.json").read_text())
    m = OT.measured_block()["explosive_rsi"]
    for src in (EX.MEASURED, js):
        top = [f for f in src["per_feature"] if f["name"] == "rsi14_pre"][0]["top"]
        for k in ("d_hit5", "ci", "d_R", "ci_R", "d_stop", "ci_stop", "conditions"):
            assert json.loads(json.dumps(m[k])) == json.loads(json.dumps(top[k])), k
        for k in ("status", "n_episodes", "run_date", "hold", "primary_outcome"):
            assert m[k] == src[k], k
    line = OT.explosive_line()
    assert "within 20 sessions" in line and "+5%" in line
    assert f"{m['d_R']:+.2f}R" in line and f"stop-out rate {m['d_stop']:+.1f} pp" in line
    assert "the date-block placebo" in line and "the one-per-date-and-name check" in line
    assert OT.measured_block()["connors"]["status"] == "unmeasured"


@pytest.mark.parametrize("mut", ["drop", "label", "orient"])
def test_16b_NEGATIVE_missing_feature_reads_not_available(monkeypatch, mut):
    from supply_demand import explosive as EX
    m = copy.deepcopy(EX.MEASURED)
    feats = m["per_feature"]
    f = [x for x in feats if x["name"] == "rsi14_pre"][0]
    if mut == "drop":
        feats.remove(f)
    elif mut == "label":
        f["top"]["label"] = "Q5"
    else:
        f["orientation"] = 1
    monkeypatch.setattr(EX, "MEASURED", m)
    line = OT.explosive_line()
    assert "not available" in line and not re.search(r"\d", line)


def test_16c_prior_c5_equals_the_doc_and_the_script():
    doc = (ROOT / OT.PRIOR_C5["doc"]).read_text(encoding="utf-8")       # no skip: a missing doc fails
    p = OT.PRIOR_C5
    row = [ln for ln in doc.splitlines() if ln.startswith("| T01 |")][0]
    assert p["verdict"] in row and f"{p['mean_net_pct']:.3f}%" in row
    assert f"[{p['ci_pct'][0]:.3f}, {p['ci_pct'][1]:.3f}]" in row
    assert f"{p['placebo_diff_pp']:.3f} pp [{p['placebo_ci_pp'][0]:.3f}, {p['placebo_ci_pp'][1]:.3f}]" in row
    assert f"beat share {p['placebo_beat_share_pct']:g}% ({p['placebo_needed_pct']}% needed)" in row
    assert f"{p['n_trades']:,} trades / {p['entry_weeks']} entry weeks" in row
    gate_b = [ln for ln in doc.splitlines() if ln.startswith("| B: strategy minus same-name, same-month placebo")][0]
    assert f"| {p['placebo_diff_pp']:.3f} pp | [{p['placebo_ci_pp'][0]:.3f}, {p['placebo_ci_pp'][1]:.3f}] |" in gate_b
    assert any(ln.startswith("| stop | none | placebo | 1,000 sets") for ln in doc.splitlines())
    assert p["stop"] is None and p["placebo_sets"] == 1000
    assert f"| oos_from | {p['window'][0]} |" in doc and p["run_date"] == "2026-10-29"
    from scripts import strategy_lab_2026_10_29 as L
    assert (p["universe_top_n"], p["r_lookback"], p["bins"], p["hold"]) == (
        L.C5_UNIVERSE_TOP_N, L.C5_R_LOOKBACK, L.C5_BINS, L.C5_HOLD) == (500, 5, 10, 5)
    line = OT.c5_line()
    assert "same names on random dates in the same month" in line and "random-date" not in line
    assert "+0.277%" in line and "-0.007 pp" in line and "1,000 placebo sets" in line and "7,446 trades" in line


# ---------------------------------------------------------------------------
# 17-18. words, never pushes / gates / writes
# ---------------------------------------------------------------------------
def test_17_words_free_of_banned_terms(monkeypatch):
    seed, frames, scan, growth = _privacy_inputs()
    entry = _build(scan, frames, seed=seed, growth=growth)
    payloads = [OT.view(entry), OT.view(entry, include_long_term=True, include_etfs=True)]
    monkeypatch.setattr(FAL, "_scan_key", lambda: "k1")
    monkeypatch.setattr(OT, "_spawn", lambda target, name: None)
    payloads.append(OT.served(now=NOW))
    words = list(HB.FORBIDDEN_WORDS) + [BANNED]
    for p in payloads:
        for s in _strings(p):
            low = s.lower()
            assert not any(w in low for w in words), s
            assert not re.search(r"\bbuy\b", low), s
    v = payloads[0]
    assert "Outside Gajjala" in v["headline"] and "display only" in v["headline"]
    assert "Wilder" in v["lines"]["definition"][0] and "1978" in v["lines"]["definition"][0]
    assert "Connors" in v["lines"]["definition"][1]
    gg = (ROOT / "docs" / "trading_gajjala_lane.md").read_text(encoding="utf-8")
    assert not re.search(r"\brsi\b|over ?sold", gg, re.IGNORECASE)


BANNED_MODS = ("push", "trading", "requests", "httpx", "urllib")
BANNED_CALLS = {"send_to_user", "insert_one", "insert_many", "update_one", "update_many", "replace_one", "delete_one",
                "delete_many", "bulk_write", "_mongo_put", "load_prices", "bulk_snapshot", "patch_latest_closes",
                "settle_closed_bars", "grouped_daily"}


def _violations(src: str) -> list:
    bad = []
    for node in ast.walk(ast.parse(src)):
        mods = []
        if isinstance(node, ast.Import):
            mods = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            mods = [node.module or ""] + [f"{node.module or ''}.{a.name}" for a in node.names]
        for m in mods:
            segs = [s for s in m.split(".") if s]
            if segs and (segs[0] in BANNED_MODS or segs[0].startswith("alpaca") or "alert_gates" in segs):
                bad.append(m)
        if isinstance(node, ast.Call):
            f = node.func
            name = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else None)
            if name in BANNED_CALLS:
                bad.append(name)
    return bad


def test_18_NEGATIVE_never_pushes_gates_or_writes():
    src = (BACKEND / "chart_maps" / "oversold_tab.py").read_text(encoding="utf-8")
    assert _violations(src) == []
    assert _violations("def f():\n    import requests\n    return requests\n") == ["requests"]
    assert _violations("def g(c):\n    c.insert_one({})\n") == ["insert_one"]
    assert _violations("def h(P):\n    P.settle_closed_bars([])\n") == ["settle_closed_bars"]
    assert _violations("def k(P):\n    P.grouped_daily('2026-12-18')\n") == ["grouped_daily"]
    assert _violations("from supply_demand import alert_gates\n") != []
    from push import subs
    assert not any("oversold" in k for k in subs.default_prefs())
    for rel in ("sepa/cli.py", "supply_demand/rules_info.py"):
        assert "oversold_tab" not in (BACKEND / rel).read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# 19-20. route, shared scan untouched
# ---------------------------------------------------------------------------
def _client():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from chart_maps import api as A
    app = FastAPI()
    app.include_router(A.router)
    return TestClient(app)


def test_19_route(monkeypatch):
    from long_term_list import api as LTA
    seed, frames, scan, growth = _privacy_inputs()
    scan["all_results"][0]["rs_rank"] = float("nan")
    _patch_sources(monkeypatch, scan, frames, seed=seed)
    monkeypatch.setattr(OT, "_growth_source", lambda: growth)
    monkeypatch.setattr(OT, "session_for", lambda now: SESSION)
    monkeypatch.setattr(FAL, "_scan_key", lambda: "k1")
    monkeypatch.setattr(OT, "_spawn", lambda target, name: target())
    monkeypatch.setattr(LTA, "_is_owner", lambda e: e == "owner@example.test")
    c = _client()
    r = c.get("/chart-maps/oversold")
    assert r.status_code == 200 and "NaN" not in r.text and "long_term" not in r.text
    assert r.json()["status"] == "ready"
    own = c.get("/chart-maps/oversold?etfs=1", headers={"X-User-Email": "owner@example.test"})
    assert any(x["key"] == "long_term" for x in own.json()["cohorts"]) and "LTONLY" in own.text
    assert c.get("/chart-maps/oversold?etfs=2").status_code == 422
    seen = []
    monkeypatch.setattr(OT, "served", lambda **k: (seen.append(k), {"status": "warming"})[1])
    from chart_maps import api as A
    resp = asyncio.run(A.chart_maps_oversold())
    assert resp.status_code == 200 and seen == [{"include_etfs": False, "include_long_term": False}]


def test_20_shared_scan_payload_is_never_mutated():
    seed, frames, scan, growth = _privacy_inputs()
    before = copy.deepcopy(scan)
    entry = _build(scan, frames, seed=seed, growth=growth)
    OT.view(entry)
    OT.view(entry, include_long_term=True, include_etfs=True)
    assert scan == before


# ---------------------------------------------------------------------------
# 21. scan ahead of the closes
# ---------------------------------------------------------------------------
def test_21_scan_ahead():
    frames = {"A": _frame(fall())}
    ahead = OT.view(_build(_scan(["A"], ts=datetime(2026, 12, 9, 10, 15, tzinfo=KL.ET).timestamp()), frames))
    assert ahead["scan_ahead"] is True and ahead["scan_session"] == "2026-12-09"
    assert any(s.startswith("Stage and RS come from the scan of 12-09 10:15 ET") for s in ahead["lines"]["data"])
    same = OT.view(_build(_scan(["A"]), frames))
    assert same["scan_ahead"] is False and same["scan_session"] == "2026-12-08"
    assert not any("Stage and RS" in s for s in same["lines"]["data"])
    none = OT.view(_build(None, {"SOXL": _frame(rise())}))
    assert none["scan_as_of"] is None and none["scan_session"] is None and none["scan_ahead"] is False


# ---------------------------------------------------------------------------
# 22. the shared FE/BE fixture
# ---------------------------------------------------------------------------
def _fixture_view():
    end_stale = pd.bdate_range(end=PREV, periods=4)[0].date()
    seed = _seed([("pankaj", "\U0001F9ED Pankaj's long-term list", ["LTA"])])
    frames = {"LTA": _frame(fall(dn=0.98)), "EXA": _frame(fall()), "SCA": _frame(rise_dip()),
              "SOXL": _frame(rise(), end=end_stale), "JMPX": _frame(_stepped(fall(), 47, 1.0 / BIG)),
              "OLDX": _frame(fall(), end=end_stale), "QUIET": _frame(rise())}
    scan = _scan(["LTA", "EXA", "SCA", "JMPX", "OLDX", "NOBX", "QUIET", _srow("SOXL", etf=True)])
    growth = {"rows": [{"symbol": "EXA"}], "built_at": "2026-12-06T21:00:00+00:00"}
    # 🩳 FROZEN live blocks under the fixture's own symbols (never SR.si_block here); SOXL gets no block
    si = {"LTA": _frozen("ABR"), "EXA": _frozen("CVI"), "SCA": _frozen("CLBK")}
    entry = _build(scan, frames, seed=seed, growth=growth, si=si)
    return json.loads(json.dumps(OT.view(entry, include_etfs=False, include_long_term=True), allow_nan=False))


def test_22_fixture_equals_the_view():
    got = _fixture_view()
    if os.environ.get("OVERSOLD_WRITE_FIXTURE") == "1":
        FIXTURE.write_text(json.dumps(got, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    want = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert got == want
    cohorts = {c for r in got["rows"] for c in r["cohorts"]}
    assert cohorts == {"long_term", "explosive", "added", "scan"}
    soxl = [r for r in got["rows"] if r["symbol"] == "SOXL"][0]
    assert soxl["state"] == "stale" and soxl["pinned"]
    assert {u["state"] for u in got["unread"]} == {"no_bars", "stale", "suspect"}


# ---------------------------------------------------------------------------
# the probe script (unit smoke — no guards, no file write)
# ---------------------------------------------------------------------------
def test_probe_script_smoke(monkeypatch):
    import importlib.util
    spec = importlib.util.spec_from_file_location("oversold_tab_probe", BACKEND / "scripts" / "oversold_tab_probe.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    seed, frames, scan, growth = _privacy_inputs()
    _patch_sources(monkeypatch, scan, frames, seed=seed)
    monkeypatch.setattr(OT, "_growth_source", lambda: growth)
    monkeypatch.setattr(FAL, "_scan_key", lambda: "k1")
    summary, payloads = mod.run(NOW, warm_calls=3)
    assert summary["public_equals_empty_seed"] is True
    assert summary["soxl_row"]["symbol"] == "SOXL"
    assert [j["symbol"] for j in summary["price_jumps"]] == ["LTJ"]
    assert summary["price_jumps"][0]["raw_rsi14"] is not None and summary["price_jumps"][0]["pair"]
    assert set(summary["views"]) == {"owner_etfs_hidden", "owner_etfs_shown", "public"}
    assert summary["held"]["suspect"]["his_lists"] == 1
    assert "long_term" not in json.dumps(payloads["public"])
    assert payloads["owner"]["status"] == "ready"
    t = summary["timings"]
    assert "warm_median_ms" not in t
    assert t["warm_request_median_ms"] >= t["warm_lookup_median_ms"] >= 0 and t["warm_calls"] == 3
    assert summary["payload_bytes"]["public"] > 0


# --------------------------------------------------------------------------
# refix 2026-12-09: the key_levels import guard (tests/test_key_levels.py ALLOWED) was
# WIDENED for the tab and its probe on the grounds that they read the session clock only.
# Pin that: any new KL.<attr> (a level, chip, tile, push) fails here.
# --------------------------------------------------------------------------
_KL_CLOCK_ONLY = {"ET", "levels_session", "ROLL_AT", "closed_frame", "_norm_index", "prev_market_day"}
_KL_PROBE_ONLY = {"closed_frame"}


def _kl_attrs(src: str) -> set:
    return {m.group(1) for m in re.finditer(r"\bKL\.([A-Za-z_][A-Za-z0-9_]*)", src)}


def test_oversold_tab_reads_only_the_key_levels_session_clock():
    src = (BACKEND / "chart_maps" / "oversold_tab.py").read_text(encoding="utf-8")
    used = _kl_attrs(src)
    assert used, "the tab must still date its read day with key_levels"
    assert used <= _KL_CLOCK_ONLY, sorted(used - _KL_CLOCK_ONLY)


def test_oversold_probe_reads_only_closed_frame_from_key_levels():
    src = (BACKEND / "scripts" / "oversold_tab_probe.py").read_text(encoding="utf-8")
    used = _kl_attrs(src)
    assert used <= _KL_PROBE_ONLY, sorted(used - _KL_PROBE_ONLY)


def test_kl_clock_pin_rejects_a_level_or_chip_read():
    assert _kl_attrs("x = KL.chip(df)\ny = KL.levels(df)\n") == {"chip", "levels"}
    assert not ({"chip", "levels"} <= _KL_CLOCK_ONLY)
    assert _kl_attrs("from supply_demand import key_levels as KL\n") == set()


def test_both_oversold_paths_are_in_the_widened_key_levels_guard():
    import tests.test_key_levels as TKL
    assert {"chart_maps/oversold_tab.py", "scripts/oversold_tab_probe.py"} <= TKL.ALLOWED
    assert "chart_maps/oversold_tabs.py" not in TKL.ALLOWED


# ---------------------------------------------------------------------------
# refix 2026-12-09 — probe numbers the doc could misreport · explosive as_of offset
# ---------------------------------------------------------------------------
def _load_probe():
    import importlib.util
    spec = importlib.util.spec_from_file_location("oversold_tab_probe_refix", BACKEND / "scripts" / "oversold_tab_probe.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _probe_run(monkeypatch, mod, warm_calls=4):
    seed, frames, scan, growth = _privacy_inputs()
    _patch_sources(monkeypatch, scan, frames, seed=seed)
    monkeypatch.setattr(OT, "_growth_source", lambda: growth)
    monkeypatch.setattr(FAL, "_scan_key", lambda: "k1")
    return mod.run(NOW, warm_calls=warm_calls)


def test_refix_probe_warm_request_times_scrub_and_json_not_the_lookup_only(monkeypatch):
    mod = _load_probe()
    encoded = []
    real_json = mod._json

    def _slow_json(obj):
        encoded.append(1)
        import time as _t
        _t.sleep(0.005)
        return real_json(obj)
    monkeypatch.setattr(mod, "_json", _slow_json)
    summary, _ = _probe_run(monkeypatch, mod, warm_calls=4)
    t = summary["timings"]
    assert len(encoded) >= 4
    assert t["warm_request_median_ms"] >= 5.0
    assert t["warm_lookup_median_ms"] < t["warm_request_median_ms"]


def test_refix_NEGATIVE_probe_lookup_time_excludes_the_encode(monkeypatch):
    mod = _load_probe()
    real_json = mod._json

    def _slow_json(obj):
        import time as _t
        _t.sleep(0.02)
        return real_json(obj)
    monkeypatch.setattr(mod, "_json", _slow_json)
    summary, _ = _probe_run(monkeypatch, mod, warm_calls=3)
    assert summary["timings"]["warm_lookup_median_ms"] < 20.0


def test_refix_probe_reports_every_create_index_and_no_non_index_write(monkeypatch):
    mod = _load_probe()
    monkeypatch.setattr(mod, "ATTEMPTED", ["price_cache.create_index", "portfolio_holdings.create_index",
                                           "price_cache.create_index"])
    summary, _ = _probe_run(monkeypatch, mod)
    assert summary["attempted_writes"] == ["portfolio_holdings.create_index", "price_cache.create_index"]
    assert summary["attempted_write_count"] == 3
    assert summary["attempted_write_calls"] == {"portfolio_holdings.create_index": 1, "price_cache.create_index": 2}
    assert summary["attempted_non_index_writes"] == []


def test_refix_NEGATIVE_probe_lists_a_non_index_write_and_main_exits_1(monkeypatch, tmp_path):
    mod = _load_probe()
    monkeypatch.setattr(mod, "ATTEMPTED", ["price_cache.create_index", "growth_board.update_one"])
    summary, _ = _probe_run(monkeypatch, mod)
    assert summary["attempted_non_index_writes"] == ["growth_board.update_one"]
    monkeypatch.setattr(mod, "OUT", tmp_path)
    for g in ("block_network", "block_writes", "stub_providers"):
        monkeypatch.setattr(mod, g, lambda: None)
    monkeypatch.setattr(mod, "run", lambda now, **k: (summary, {"owner": {}, "public": {}}))
    assert mod.main([]) == 1
    clean = dict(summary, attempted_non_index_writes=[], public_equals_empty_seed=True, refused_connects=[])
    monkeypatch.setattr(mod, "run", lambda now, **k: (clean, {"owner": {}, "public": {}}))
    assert mod.main([]) == 0


def test_refix_explosive_as_of_naive_mongo_stamp_is_served_as_utc():
    got = OT.explosive_cohort(lambda: {"rows": [{"symbol": "EXP"}],
                                       "built_at": datetime(2026, 12, 9, 6, 12, 42, 250000)})
    assert got["as_of"] == "2026-12-09T06:12:42.250000+00:00"
    assert datetime.fromisoformat(got["as_of"]).utcoffset().total_seconds() == 0


def test_refix_NEGATIVE_explosive_as_of_aware_string_and_none_unchanged():
    aware = datetime(2026, 12, 9, 1, 12, tzinfo=KL.ET)
    assert OT.explosive_cohort(lambda: {"rows": [], "built_at": aware})["as_of"] == aware.isoformat()
    assert OT.explosive_cohort(lambda: {"rows": [], "built_at": "2026-12-06T21:00:00+00:00"})["as_of"] \
        == "2026-12-06T21:00:00+00:00"
    assert OT.explosive_cohort(lambda: {"rows": [], "built_at": None})["as_of"] is None
    assert OT.explosive_cohort(lambda: {"rows": [{"symbol": "X"}]})["as_of"] is None


def test_refix_explosive_cohort_block_carries_the_offset_in_the_view():
    frames = {s: _frame(fall()) for s in ("EXP", "SCN")}
    v = OT.view(_build(_scan(["EXP", "SCN"]), frames,
                       growth={"rows": [{"symbol": "EXP"}], "built_at": datetime(2026, 12, 7, 21, 5)}))
    ex = [c for c in v["cohorts"] if c["key"] == "explosive"][0]
    assert ex["as_of"] == "2026-12-07T21:05:00+00:00"


# ---------------------------------------------------------------------------
# 🩳 short interest (spec ossi rev 2, 2026-12-09) — T1-T9. Blocks are FROZEN live dicts (copies); the real
# SR.si_block checks live in tests/test_oversold_si_2026_12_09.py.
# ---------------------------------------------------------------------------
from chart_maps import oversold_si as OSI                       # noqa: E402

NEWER = "2026-11-28"


def _si_inputs():
    """The privacy inputs + a frozen block per listed name; LTONLY (Long Term only) on a NEWER settlement."""
    seed, frames, scan, growth = _privacy_inputs()
    si = {"LOWX": _frozen("ABR"), "AAA": _frozen("BKKT"), "BBB": _frozen("TFSL"), "LTEX": _frozen("HIMS"),
          "LTETF": _frozen("CVI"), "SOXL": _frozen("SOXL"),
          "LTONLY": _frozen("CSIQ", settlement_date=NEWER, next_settlement_date="2026-12-15",
                            next_due_on="2026-12-24")}
    return seed, frames, scan, growth, si


def test_T1_one_si_read_per_build_listed_symbols_only():
    seed, frames, scan, growth, si = _si_inputs()
    asked = []

    def _rd(syms, today):
        asked.append((list(syms), today))
        return si
    entry = _build(scan, frames, seed=seed, growth=growth, si=_rd)
    assert len(asked) == 1 and asked[0][1] == SESSION
    assert asked[0][0] == [r["symbol"] for r in entry["rows"]]
    assert set(asked[0][0]) == {"LOWX", "LTETF", "LTONLY", "LTEX", "BBB", "SOXL"}
    # NEGATIVE: a universe name with no tag (AAA, QUIET) and a held name (LTJ jumped, LTNB no bars) are never asked
    assert "AAA" not in asked[0][0] and "AAA" in si
    asked.clear()
    _build(_scan(["A", "QUIET"]), {"A": _frame(fall()), "QUIET": _frame(rise())}, si=_rd)
    assert asked[0][0] == ["SOXL", "A"] and "QUIET" not in asked[0][0]
    asked.clear()
    _build(scan, frames, seed=seed, growth=growth, si=_rd)
    assert not ({"LTJ", "LTNB"} & set(asked[0][0]))


def test_T2_default_view_unchanged_by_the_si_read():
    seed, frames, scan, growth, si = _si_inputs()
    for kw in ({}, {"include_long_term": True}, {"include_etfs": True}, {"include_long_term": True, "include_etfs": True}):
        a = OT.view(_build(scan, frames, seed=seed, growth=growth, si=si), **kw)
        b = OT.view(_build(scan, frames, seed=seed, growth=growth), **kw)          # the SI read failed (default)
        assert _syms(a) == _syms(b), kw
        for k in ("counts", "cohorts", "unread", "headline"):
            assert a[k] == b[k], (kw, k)
        assert [{k: v for k, v in r.items() if k != "si"} for r in a["rows"]] == \
               [{k: v for k, v in r.items() if k != "si"} for r in b["rows"]]
        assert {k: v for k, v in a["lines"].items() if k != "short_interest"} == b["lines"]
        assert "short_interest" in a["lines"] and "short_interest" not in b["lines"]
        assert a["si_view"]["state"] == "ready" and b["si_view"]["state"] == "unread"
    assert OT.COUNT_KEYS == ("universe", "read", "no_bars", "stale", "suspect", "short_200", "listed", "wilder",
                             "connors", "both", "thin", "liquid", "hidden_etfs", "etfs_shown", "unread_unnamed")


def test_T3_si_view_per_view_and_public_equals_the_empty_seed_build():
    seed, frames, scan, growth, si = _si_inputs()
    entry = _build(scan, frames, seed=seed, growth=growth, si=si)
    empty = _build(scan, frames, seed=EMPTY_SEED, growth=growth, si=si)
    for etfs in (False, True):
        pub, pe = OT.view(entry, include_etfs=etfs), OT.view(empty, include_etfs=etfs)
        for k in SERVED_KEYS:
            assert pub[k] == pe[k], (etfs, k)
        own = OT.view(entry, include_etfs=etfs, include_long_term=True)
        # NEGATIVE: the Long-Term-only name is never in a public order or anywhere in the public JSON
        assert "LTONLY" in own["si_view"]["order"] and "LTONLY" not in pub["si_view"]["order"]
        assert "LTONLY" not in json.dumps(pub, ensure_ascii=False)
        # NEGATIVE [C5]: its NEWER settlement moves the owner view only
        assert NEWER in own["si_view"]["settlements"] and NEWER not in pub["si_view"]["settlements"]
        assert own["si_view"]["next_due_on"] == "2026-12-24" and pub["si_view"]["next_due_on"] == "2026-12-11"
        for k in ("settlements", "next_settlement_date", "next_due_on", "past_due", "due_line"):
            assert pub["si_view"][k] == pe["si_view"][k], k
        assert pub["lines"]["short_interest"] == pe["lines"]["short_interest"]
        assert NEWER not in json.dumps(pub["lines"], ensure_ascii=False)
        # [C4] the pinned SOXL row is not_oversold in every view
        for v in (pub, own):
            assert "SOXL" in _syms(v) and "SOXL" not in v["si_view"]["order"]
            assert OSI.bucket([r for r in v["rows"] if r["symbol"] == "SOXL"][0]) == "not_oversold"
            c = v["si_view"]["counts"]
            assert sum(c[b] for b in OSI.BUCKETS) == c["listed"] == len(v["rows"])
    shown = OT.view(entry, include_etfs=True)
    hidden = OT.view(entry)
    assert "LTETF" in shown["si_view"]["order"] and "LTETF" not in hidden["si_view"]["order"]


def test_T3b_NEGATIVE_blocks_for_long_term_only_names_only_read_unread_in_public():
    seed, frames, scan, growth, _ = _si_inputs()
    only = {"LTONLY": _frozen("CSIQ")}
    entry = _build(scan, frames, seed=seed, growth=growth, si=only)
    empty = _build(scan, frames, seed=EMPTY_SEED, growth=growth, si=only)
    pub, pe = OT.view(entry), OT.view(empty)
    assert pub["si_view"]["state"] == pe["si_view"]["state"] == "unread"
    assert pub["si_view"] == pe["si_view"] and pub["si_view"]["order"] == [] and pub["si_view"]["fault"]
    assert "short_interest" not in pub["lines"]
    own = OT.view(entry, include_long_term=True)
    assert own["si_view"]["state"] == "ready" and own["si_view"]["order"] == ["LTONLY"]


@pytest.mark.parametrize("bad", ["raise", "none", "empty", "list"])
def test_T4_NEGATIVE_failed_si_read_serves_the_tab_blank_and_unread(monkeypatch, bad):
    def _rd(syms, today):
        if bad == "raise":
            raise RuntimeError("mongo down")
        return {"none": None, "empty": {}, "list": [1]}[bad]
    _patch_sources(monkeypatch, _scan(["A", "B"]), {"A": _frame(fall()), "B": _frame(fall(dn=0.98))}, si=_rd)
    monkeypatch.setattr(FAL, "_scan_key", lambda: "k1")
    monkeypatch.setattr(OT, "_spawn", lambda target, name: target())
    p = OT.served(now=NOW)
    assert p["status"] == "ready" and set(_syms(p)) == {"SOXL", "A", "B"}
    assert all(r["si"] is None for r in p["rows"])
    sv = p["si_view"]
    assert sv["state"] == "unread" and sv["order"] == [] and isinstance(sv["fault"], str) and sv["fault"]
    assert "short_interest" not in p["lines"]
    assert len(OT._memo) == 1 and OSI.unread(list(OT._memo.values())[0]["si_meta"])
    json.dumps(p, allow_nan=False)


def test_T5_route_scrubs_a_nan_block_and_serves_si_view(monkeypatch):
    seed, frames, scan, growth, si = _si_inputs()
    si["BBB"] = _frozen("BKKT", pct_of_float=float("nan"), days_to_cover=float("inf"),
                        pct_of_shares_out=float("-inf"))
    _patch_sources(monkeypatch, scan, frames, seed=seed, si=si)
    monkeypatch.setattr(OT, "_growth_source", lambda: growth)
    monkeypatch.setattr(OT, "session_for", lambda now: SESSION)
    monkeypatch.setattr(FAL, "_scan_key", lambda: "k1")
    monkeypatch.setattr(OT, "_spawn", lambda target, name: target())
    r = _client().get("/chart-maps/oversold")
    assert r.status_code == 200 and "NaN" not in r.text and "Infinity" not in r.text
    body = r.json()
    assert body["si_view"]["state"] == "ready" and "BBB" not in body["si_view"]["order"]
    bbb = [x for x in body["rows"] if x["symbol"] == "BBB"][0]
    assert bbb["si"]["state"] == "no_pct" and bbb["si"]["pct"] is None and bbb["si"]["note"] == OSI.WORD_NO_PCT


def test_T6_memo_one_si_read_and_the_unread_retry(monkeypatch):
    reads = []
    state = {"si": None}

    def _rd(syms, today):
        reads.append(list(syms))
        return state["si"]
    _patch_sources(monkeypatch, _scan(["A"]), {"A": _frame(fall())}, si=_rd)
    monkeypatch.setattr(FAL, "_scan_key", lambda: "k1")
    spawned = []
    monkeypatch.setattr(OT, "_spawn", lambda target, name: (spawned.append(name), target()))
    state["si"] = {"A": _frozen("ABR")}
    OT.served(now=NOW)
    OT.served(now=NOW)
    assert len(reads) == 1 and len(spawned) == 1
    key = list(OT._memo)[0]
    # a READY entry past FAIL_RETRY_SEC spawns nothing
    OT._memo[key]["built_ts"] = OT.time.time() - (OT.FAIL_RETRY_SEC + 1)
    OT.served(now=NOW)
    assert len(spawned) == 1 and len(reads) == 1


def test_T6b_NEGATIVE_an_unread_si_entry_retries_at_fail_retry_sec(monkeypatch):
    state = {"si": None}
    reads = []

    def _rd(syms, today):
        reads.append(1)
        return state["si"]
    _patch_sources(monkeypatch, _scan(["A"]), {"A": _frame(fall())}, si=_rd)
    monkeypatch.setattr(FAL, "_scan_key", lambda: "k1")
    OT.cached_or_warm(now=NOW, sync=True)
    key = list(OT._memo)[0]
    assert OSI.unread(OT._memo[key]["si_meta"])
    assert OT._ttl(OT._memo[key]) == OT.FAIL_RETRY_SEC
    pending = []
    monkeypatch.setattr(OT, "_spawn", lambda target, name: pending.append(target))
    OT._memo[key]["built_ts"] = OT.time.time() - (OT.FAIL_RETRY_SEC - 1)
    p = OT.served(now=NOW)
    assert pending == [] and p["si_view"]["state"] == "unread"
    OT._memo[key]["built_ts"] = OT.time.time() - (OT.FAIL_RETRY_SEC + 1)
    held = [OT.served(now=NOW) for _ in range(3)]
    assert len(pending) == 1 and all(h["status"] == "ready" and h["si_view"]["state"] == "unread" for h in held)
    state["si"] = {"A": _frozen("ABR")}
    pending[0]()
    fresh = OT.served(now=NOW)
    assert fresh["si_view"]["state"] == "ready" and fresh["si_view"]["order"] == ["A"]
    assert OT._ttl(OT._memo[key]) == OT.MEMO_TTL_SEC and len(reads) == 2


def test_T6c_NEGATIVE_an_entry_with_no_si_meta_keeps_the_hour():
    assert OT._ttl({"built_ts": 1}) == OT.MEMO_TTL_SEC
    assert OT._ttl({"si_meta": None}) == OT.MEMO_TTL_SEC
    assert OT._ttl({"si_meta": {"state": "ready"}}) == OT.MEMO_TTL_SEC
    assert OT._ttl({"si_meta": {"state": "unread"}}) == OT.FAIL_RETRY_SEC
    v = OT.view({"session_iso": SESSION.isoformat(), "scan_meta": {}, "cohort_meta": {}, "reads": [], "held": [],
                 "rows": [{"symbol": "A", "cohorts": ("scan",), "rsi14": 10.0, "is_etf": False, "pinned": False,
                           "tags": ["wilder"], "liquid": True, "state": "ok"}]})
    assert v["si_view"]["state"] == "unread" and "si" not in v["rows"][0]


def test_T7_warming_and_error_payloads_carry_no_si_view(monkeypatch):
    monkeypatch.setattr(FAL, "_scan_key", lambda: "k1")
    monkeypatch.setattr(OT, "_spawn", lambda target, name: None)
    w = OT.served(now=NOW)
    assert w["status"] == "warming" and w["si_view"] is None and "short_interest" not in w["lines"]
    monkeypatch.setattr(OT, "_warming", set())

    def _boom(session, **k):
        raise RuntimeError("frames down")
    monkeypatch.setattr(OT, "build", _boom)
    monkeypatch.setattr(OT, "_spawn", lambda target, name: target())
    e = OT.served(now=NOW)
    assert e["status"] == "error" and e["si_view"] is None and "short_interest" not in e["lines"]


def test_T8_words_free_of_banned_terms_with_frozen_blocks():
    seed, frames, scan, growth, si = _si_inputs()
    entry = _build(scan, frames, seed=seed, growth=growth, si=si)
    words = list(HB.FORBIDDEN_WORDS) + [BANNED]
    for p in (OT.view(entry), OT.view(entry, include_long_term=True, include_etfs=True)):
        assert p["si_view"]["state"] == "ready" and len(p["lines"]["short_interest"]) == 5
        served = [s for s in _strings({k: v for k, v in p.items() if k != "rows"})]
        for s in served:
            low = s.lower()
            assert not any(w in low for w in words), s
            assert not re.search(r"\bbuy\b", low), s
            assert "squeez" not in low, s


def test_T8b_regenerated_fixture_holds_every_si_case():
    got = json.loads(FIXTURE.read_text(encoding="utf-8"))
    by = {r["symbol"]: r for r in got["rows"]}
    assert all("si" in r for r in got["rows"])
    assert by["LTA"]["si"]["high"] and by["LTA"]["si"]["mark"] is None and by["LTA"]["si"]["note"] is None
    exa = by["EXA"]["si"]
    assert exa["high"] and exa["mark"] == OSI.MARK_FLOAT and exa["unconfirmed"]
    assert exa["note"] == OSI.WORD_NOT_CHECKED
    assert by["SCA"]["si"]["state"] == "no_float" and by["SCA"]["si"]["note"] == OSI.WORD_NO_FLOAT
    assert by["SOXL"]["si"] is None and OSI.bucket(by["SOXL"]) == "not_oversold"
    sv = got["si_view"]
    assert sv["state"] == "ready" and sv["order"] == ["LTA", "EXA"] and "SOXL" not in sv["order"]
    assert len(got["lines"]["short_interest"]) == 5
    assert sum(sv["counts"][b] for b in OSI.BUCKETS) == sv["counts"]["listed"] == len(got["rows"])


def test_T9_probe_reports_the_si_read(monkeypatch):
    mod = _load_probe()
    assert "si_view" in mod.EQUAL_KEYS and set(SERVED_KEYS) <= set(mod.EQUAL_KEYS)
    seed, frames, scan, growth, si = _si_inputs()
    _patch_sources(monkeypatch, scan, frames, seed=seed, si=si)
    monkeypatch.setattr(OT, "_growth_source", lambda: growth)
    monkeypatch.setattr(FAL, "_scan_key", lambda: "k1")
    summary, payloads = mod.run(NOW, warm_calls=3)
    t = summary["timings"]
    assert t["si_read_s"] >= 0 and t["warm_request_no_si_median_ms"] >= 0
    assert t["compute_s"] <= t["cold_build_s"]
    s = summary["si"]
    assert s["meta_state"] == "ready" and s["cut_pct"] == OSI.cut() and s["today"]
    assert set(s["views"]) == {"owner_etfs_hidden", "owner_etfs_shown", "public"}
    assert s["views"]["public"]["state"] == "ready" and "LTONLY" not in s["views"]["public"]["order_head"]
    assert "LTONLY" in s["views"]["owner_etfs_hidden"]["order_head"]
    assert summary["public_equals_empty_seed"] is True
    pb = summary["payload_bytes"]
    assert 0 < pb["owner_no_si"] < pb["owner"]
    bare = mod._no_si(payloads["owner"])
    assert "si_view" not in bare and "short_interest" not in bare["lines"] and all("si" not in r for r in bare["rows"])
    assert "si_view" in payloads["owner"]                                   # never mutated


def test_T9b_NEGATIVE_probe_with_an_unread_si_read_reports_unread(monkeypatch):
    mod = _load_probe()
    summary, _ = _probe_run(monkeypatch, mod, warm_calls=2)               # _patch_sources default: si unread
    assert summary["si"]["meta_state"] == "unread"
    assert all(v["state"] == "unread" and v["order_head"] == [] for v in summary["si"]["views"].values())
