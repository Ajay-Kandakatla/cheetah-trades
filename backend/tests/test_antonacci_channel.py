"""WP-D: Antonacci channel engine, total-return index, industry map, seed file (spec antonacci 2026-12-24 §1, §8 PR2).

Fixture bars: `fixtures/antonacci/etf_bars_2026_12_24.json`, a read-only find() of `price_cache` on 2026-12-24.
Expected last-bar values: `fixtures/antonacci/preview_last_bar_2026_12_24.json`, from the independently checked
preview on the same bars."""
from __future__ import annotations

import copy
import json
import math
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pytest

from sepa.antonacci import channel as C
from sepa.antonacci import tri as T
from sepa.short_term import bars as B

FX = Path(__file__).parent / "fixtures" / "antonacci"
BARS = json.loads((FX / "etf_bars_2026_12_24.json").read_text())["symbols"]
PREVIEW = json.loads((FX / "preview_last_bar_2026_12_24.json").read_text())
SESSIONS_2026 = B.market_days(date(2026, 1, 2), date(2026, 12, 24))


def frame(sym):
    meta = B.frame_from_doc(BARS[sym])
    cl = B.closed(meta)
    assert cl["partial"] is None
    return cl["closed"]


def flat_frame(closes, start=date(2020, 1, 1), opens=None):
    days = pd.bdate_range(start, periods=len(closes))
    df = pd.DataFrame({"close": [float(c) for c in closes]}, index=days)
    df["open"] = [float(o) for o in opens] if opens is not None else df["close"] + 0.5
    df["high"] = df[["open", "close"]].max(axis=1) + 1.0
    df["low"] = df[["open", "close"]].min(axis=1) - 1.0
    return df


def ref_bands(df):
    """Independent pandas form of Eq 3-7, 11 (the preview's arithmetic)."""
    c = df["close"].astype(float)
    mac20 = c.diff().abs().rolling(20).mean()
    mac40 = c.diff().abs().rolling(40).mean()
    e20 = c.ewm(span=20, adjust=False).mean()
    e40 = c.ewm(span=40, adjust=False).mean()
    kup = e20 + 1.4 * 2 * mac20
    kdn = e40 - 1.4 * 2 * mac40
    return pd.DataFrame({"upper": pd.concat([c.rolling(20).max(), kup], axis=1).min(axis=1, skipna=False),
                         "lower": pd.concat([c.rolling(40).min(), kdn], axis=1).max(axis=1, skipna=False),
                         "kup": kup, "kdn": kdn})


def evs(res):
    return [(e["kind"], e["date"], round(e["level"], 9)) for e in res["events"]]


# ── constants are the paper's ──────────────────────────────────────────────────────────────────────────────────
def test_constants_are_the_papers():
    assert (C.ENTRY_N, C.EXIT_N, C.K_MULT, C.ATR_PROXY) == (20, 40, 2.0, 1.4)
    assert C.BAND_MULT == pytest.approx(2.8)
    assert len(C.PAPER_ETFS) == 31 and len(set(C.PAPER_ETFS)) == 31
    assert C.WARMUP_BARS == 252
    assert C.rules_version(C.BASIS_PRICE) != C.rules_version(C.BASIS_TOTAL_RETURN)
    with pytest.raises(ValueError):
        C.rules_version("adjusted")


# ── hand-worked equations ──────────────────────────────────────────────────────────────────────────────────────
def test_hand_worked_bands_after_one_jump():
    df = flat_frame([100.0] * 41 + [101.0])
    res = C.run(df, warmup=10_000)
    b = res["bars"][-1]
    ema20 = 100 + (2 / 21) * 1.0
    ema40 = 100 + (2 / 41) * 1.0
    assert b["ema20"] == pytest.approx(ema20, abs=1e-12)                       # EMA alpha 2/(n+1), seed 1st close
    assert b["keltner_up"] == pytest.approx(ema20 + 2.8 * (1 / 20), abs=1e-12)  # Eq 3
    assert b["donchian_up"] == 101.0                                          # Eq 5: closes, today included
    assert b["upper"] == pytest.approx(min(101.0, ema20 + 0.14), abs=1e-12)   # Eq 7
    assert b["keltner_dn"] == pytest.approx(ema40 - 2.8 * (1 / 40), abs=1e-12)  # Eq 4
    assert b["donchian_dn"] == 100.0                                          # Eq 6
    assert b["lower"] == pytest.approx(max(100.0, ema40 - 0.07), abs=1e-12)   # Eq 11


def test_bands_match_independent_pandas_form_on_real_bars():
    for sym in ("XBI", "SMH", "XOP"):
        df = frame(sym)
        res = C.run(df)
        ref = ref_bands(df)
        mine = pd.DataFrame(res["bars"]).set_index("date")
        for i in range(45, len(df)):
            d = df.index[i].date()
            assert mine.loc[d, "upper"] == pytest.approx(ref["upper"].iloc[i], abs=1e-9)
            assert mine.loc[d, "lower"] == pytest.approx(ref["lower"].iloc[i], abs=1e-9)


def test_highs_and_lows_change_nothing_in_the_paper_form():
    df = frame("SMH")
    base = C.run(df)
    df2 = df.copy()
    df2["high"] = df2["high"] * 1.37 + 5
    df2["low"] = df2["low"] * 0.61
    other = C.run(df2)
    assert evs(base) == evs(other)
    assert base["bars"][-1]["upper"] == other["bars"][-1]["upper"]
    # ...but they DO move the labelled research variant
    a1, a2 = C.bands_true_atr(df), C.bands_true_atr(df2)
    assert a1["form"] == C.FORM_TRUE_ATR and base["form"] == C.FORM_PAPER
    assert a1["bars"][-1]["keltner_up"] != a2["bars"][-1]["keltner_up"]


def test_true_atr_variant_is_separate_and_never_seeded():
    df = frame("XBI")
    a = C.bands_true_atr(df)
    p = C.run(df)
    assert a["bars"][-1]["keltner_up"] != pytest.approx(p["bars"][-1]["keltner_up"], abs=1e-6)
    with pytest.raises(ValueError):
        C.seed_from_run("XBI", a)
    with pytest.raises(ValueError):
        C.run(df, form="atr")
    with pytest.raises(ValueError):
        C.bands_true_atr(df[["open", "close"]])


# ── entry: yesterday's band, >= ; exit: strict below the ratcheted stop ────────────────────────────────────────
def test_entry_uses_yesterdays_band_not_todays():
    disagree, n_checked = 0, 0
    for sym in ("XBI", "SMH", "MLPX", "XOP", "GDX", "SPY"):
        df = frame(sym)
        res = C.run(df)
        rows = res["bars"]
        entries = {e["date"] for e in res["events"] if e["kind"] == C.ENTRY}
        in_trend_before = False
        for i in range(1, len(rows)):
            prev, cur = rows[i - 1], rows[i]
            if not in_trend_before and i >= C.WARMUP_BARS and prev["upper"] is not None:
                n_checked += 1
                by_yesterday = cur["close"] >= prev["upper"]
                by_today = cur["close"] >= cur["upper"]
                assert (cur["date"] in entries) == by_yesterday
                if by_today != by_yesterday:
                    disagree += 1
            in_trend_before = cur["in_trend"]
    assert n_checked > 500
    assert disagree > 0                     # the two readings differ on real bars, so a same-day mutation fails here


def test_entry_is_greater_or_equal_and_exit_is_strictly_below():
    df = flat_frame([100.0] * 60)
    res = C.run(df, warmup=45)
    first = res["events"][0]
    assert first["kind"] == C.ENTRY and first["date"] == df.index[45].date()   # 100 >= upper 100 (Eq 7, ">=")
    assert first["on_or_before"] is True
    # flat at the stop: never exits (strict "below")
    assert all(e["kind"] == C.ENTRY for e in res["events"]) and len(res["events"]) == 1
    df2 = flat_frame([100.0] * 60 + [99.99])
    res2 = C.run(df2, warmup=45)
    assert [e["kind"] for e in res2["events"]] == [C.ENTRY, C.EXIT]
    assert res2["events"][1]["level"] == 100.0
    df3 = flat_frame([100.0] * 45 + [99.99] + [99.99] * 5)
    assert C.run(df3, warmup=45)["events"] == []                               # below the band: no entry


def test_no_exit_check_on_the_entry_day_and_first_stop_is_entry_day_lower_band():
    closes = [100.0] * 50 + [105.0, 90.0]
    df = flat_frame(closes)
    res = C.run(df, warmup=50)
    kinds = [(e["kind"], e["date"]) for e in res["events"]]
    assert kinds[0] == (C.ENTRY, df.index[50].date())
    entry_lower = res["bars"][50]["lower"]
    assert res["bars"][50]["stop"] is None                         # entry day: no stop, no exit check
    assert res["bars"][51]["stop"] == pytest.approx(entry_lower)   # Eq 12 with no prior stop
    assert kinds[1] == (C.EXIT, df.index[51].date())


def test_stop_never_falls_and_the_ratchet_binds_on_real_bars():
    bound = 0
    for sym in ("XBI", "SMH", "MLPX", "XOP", "GDX", "SPY", "KRE"):
        res = C.run(frame(sym))
        rows = res["bars"]
        for i in range(1, len(rows)):
            a, b = rows[i - 1], rows[i]
            if a["stop"] is not None and b["stop"] is not None:
                assert b["stop"] >= a["stop"]
                if a["lower"] is not None and a["lower"] < a["stop"]:
                    bound += 1
                    assert b["stop"] == a["stop"]
    assert bound > 0                         # the band fell under the held stop at least once: the ratchet mattered


def test_warm_up_no_signal_in_the_first_252_bars():
    for sym in ("XBI", "SMH", "SPY"):
        res = C.run(frame(sym))
        assert all(e["bar"] >= C.WARMUP_BARS for e in res["events"])
    df = flat_frame([100.0] * 300)
    res = C.run(df)
    assert res["events"][0]["bar"] == C.WARMUP_BARS and res["events"][0]["on_or_before"] is True


def test_a_later_bar_changes_no_earlier_signal():
    df = frame("SMH")
    full = C.run(df)
    for cut in (300, 377, 420, 470, len(df) - 1):
        part = C.run(df.iloc[:cut])
        assert evs(part) == [e for e in evs(full) if e[1] <= df.index[cut - 1].date()]


# ── fills: next executable session's open, never the signal close ──────────────────────────────────────────────
def test_fill_is_next_open_never_same_close():
    df = frame("XBI")
    res = C.run(df)
    days = [d.date() for d in df.index]
    assert res["events"]
    for e in res["events"]:
        if e["fill_pending"]:
            assert e["date"] == days[-1]
            continue
        j = days.index(e["date"])
        assert e["fill_date"] == days[j + 1]
        assert e["fill_open"] == pytest.approx(float(df["open"].iloc[j + 1]))
        assert e["fill_date"] > e["date"]


def test_fill_skips_a_bar_with_no_open_and_is_pending_on_the_last_bar():
    closes = [100.0] * 50 + [105.0, 106.0, 107.0]
    opens = closes[:]
    df = flat_frame(closes, opens=opens)
    df.iloc[51, df.columns.get_loc("open")] = float("nan")
    e = C.run(df, warmup=50)["events"][0]
    assert e["fill_date"] == df.index[52].date() and e["fill_open"] == 107.0
    df2 = flat_frame([100.0] * 50 + [105.0])
    e2 = C.run(df2, warmup=50)["events"][0]
    assert e2["fill_pending"] is True and e2["fill_date"] is None and e2["fill_open"] is None


# ── missing sessions (§1.3) ────────────────────────────────────────────────────────────────────────────────────
def test_missing_session_in_last_40_is_stale_never_active():
    df = frame("XBI")
    ok = C.live_state("XBI", df, sessions=SESSIONS_2026)
    assert ok["state"] == C.ACTIVE and C.qualifies(ok)
    holed = df.drop(df.index[-10])
    st = C.live_state("XBI", holed, sessions=SESSIONS_2026)
    assert st["state"] == C.STALE and "missing session" in st["reason"] and not C.qualifies(st)
    assert st["gappy_last_40"] is True


def test_missing_session_older_flags_gappy_and_gives_no_signal_that_day():
    df = frame("SMH")
    full = C.run(df, sessions=SESSIONS_2026)
    target = next(e for e in full["events"] if e["date"] >= date(2026, 3, 1))
    assert target["gappy"] is False
    holed = df[[d.date() != target["date"] for d in df.index]]
    res = C.run(holed, sessions=SESSIONS_2026)
    assert target["date"] not in {e["date"] for e in res["events"]}
    later = [e for e in res["events"] if e["date"] > target["date"]]
    assert later and later[0]["gappy"] is True
    far = [e for e in res["events"] if e["date"] > target["date"] + timedelta(days=90)]
    assert all(e["gappy"] is False for e in far)
    old = [e for e in res["events"] if e["date"] < date(2025, 1, 2)]
    assert all(e["gappy"] is None for e in old)          # outside the calendar: unknown, never "clean"


def test_stale_last_bar_and_unknown_calendar_never_active():
    kre = C.live_state("KRE", frame("KRE"), sessions=SESSIONS_2026)
    assert kre["state"] == C.STALE and "older than the session" in kre["reason"]
    xbi = C.live_state("XBI", frame("XBI"), sessions=None)
    assert xbi["state"] == C.STALE and "calendar" in xbi["reason"]
    short = C.live_state("XBI", frame("XBI"), sessions=SESSIONS_2026[-20:])
    assert short["state"] == C.STALE


def test_no_history_and_no_etf_states():
    df = frame("XBI")
    assert C.live_state("XBI", df.iloc[-252:], sessions=SESSIONS_2026)["state"] == C.NO_HISTORY
    assert C.live_state("XBI", df.iloc[-253:], sessions=SESSIONS_2026)["state"] in (C.ACTIVE, C.INACTIVE)
    assert C.live_state("XBI", None, sessions=SESSIONS_2026)["state"] == C.NO_HISTORY
    assert C.live_state(None, df, sessions=SESSIONS_2026)["state"] == C.NO_ETF


# ── equality with the independently checked preview (5 ETFs + SPY + a stale one) ───────────────────────────────
@pytest.mark.parametrize("sym", ["XBI", "SMH", "MLPX", "XOP", "GDX", "SPY", "KRE"])
def test_last_bar_equals_preview(sym):
    exp = PREVIEW["rows"][sym]
    df = frame(sym)
    assert len(df) == exp["bars"] and df.index[0].date().isoformat() == exp["first_bar"]
    st = C.live_state(sym, df, sessions=SESSIONS_2026)
    assert st["state"] == exp["status"]
    assert st["as_of"] == exp["last_bar"]
    half_cent = 0.005 + 1e-9
    assert abs(st["close"] - exp["close"]) <= half_cent
    assert abs(st["upper_band"] - exp["upper_band_today"]) <= half_cent
    assert abs(st["lower_band"] - exp["lower_band_today"]) <= half_cent
    if exp["trend_since"]:
        assert st["entry_date"] == exp["trend_since"]
        assert abs(st["stop_next_session"] - exp["stop_next_session"]) <= half_cent
    else:
        assert st["entry_date"] is None and st["stop_next_session"] is None


def test_preview_fixture_has_both_states_and_a_last_bar_entry():
    rows = PREVIEW["rows"]
    assert {r["status"] for r in rows.values()} == {"active", "inactive", "stale"}
    assert rows["MLPX"]["trend_since"] == rows["MLPX"]["last_bar"]
    st = C.live_state("MLPX", frame("MLPX"), sessions=SESSIONS_2026)
    assert st["last_event"]["kind"] == C.ENTRY and st["last_event"]["fill_date"] is None   # fills next session


# ── seed (§1.4) ────────────────────────────────────────────────────────────────────────────────────────────────
def _seed_at(sym, d):
    df = frame(sym)
    cut = df[[x.date() <= d for x in df.index]]
    seed = C.seed_from_run(sym, C.run(cut), source_hashes={"t": "x"})
    return df, json.loads(json.dumps(seed))          # through JSON, as the file stores it


@pytest.mark.parametrize("sym", ["XBI", "SMH", "MLPX", "XOP", "GDX", "SPY"])
def test_seed_roll_12_15_to_12_24_equals_full_recompute(sym):
    df, seed = _seed_at(sym, date(2026, 12, 15))
    assert seed["seed_date"] == "2026-12-15" and len(seed["closes"]) == C.EXIT_N + 1
    rolled = C.live_state(sym, df, sessions=SESSIONS_2026, seed=seed)
    full = C.live_state(sym, df, sessions=SESSIONS_2026)
    assert rolled["seeded"] is True and full["seeded"] is False
    for k in ("state", "entry_date", "close", "stop_next_session", "upper_band", "lower_band", "keltner_up",
              "donchian_dn"):
        assert rolled[k] == full[k], k


def test_seed_survives_a_2_for_1_split_after_the_seed():
    df, seed = _seed_at("SMH", date(2026, 12, 15))
    base = C.live_state("SMH", df, sessions=SESSIONS_2026, seed=seed)
    split_df = df.copy()
    for col in ("open", "high", "low", "close"):
        split_df[col] = split_df[col] * 0.5                  # back-adjusted history after a 2:1 on 12-18
    splits = [{"execution_date": "2026-12-18", "split_from": 1, "split_to": 2}]
    st = C.live_state("SMH", split_df, sessions=SESSIONS_2026, seed=seed, splits=splits)
    assert st["state"] == base["state"] == C.ACTIVE
    assert st["entry_date"] == base["entry_date"]
    assert st["stop_next_session"] == pytest.approx(base["stop_next_session"] * 0.5, abs=1e-3)
    # negative: no split on file -> refused, never silently "equal"
    nos = C.live_state("SMH", split_df, sessions=SESSIONS_2026, seed=seed)
    assert nos["state"] == C.STALE and nos["reason"] == C.SEED_MISMATCH
    # negative: a split on file that does not explain the ratio -> refused
    wrong = [{"execution_date": "2026-12-18", "split_from": 1, "split_to": 3}]
    assert C.live_state("SMH", split_df, sessions=SESSIONS_2026, seed=seed, splits=wrong)["state"] == C.STALE
    # negative: a split before the seed date does not explain it either
    early = [{"execution_date": "2026-12-01", "split_from": 1, "split_to": 2}]
    assert C.live_state("SMH", split_df, sessions=SESSIONS_2026, seed=seed, splits=early)["state"] == C.STALE


def test_mismatched_seed_refuses_and_cent_rule():
    df, seed = _seed_at("XBI", date(2026, 12, 15))
    bad = copy.deepcopy(seed)
    bad["closes"][5][1] += 0.02
    st = C.live_state("XBI", df, sessions=SESSIONS_2026, seed=bad)
    assert st["state"] == C.STALE and st["reason"] == C.SEED_MISMATCH and not C.qualifies(st)
    near = copy.deepcopy(seed)
    near["closes"][5][1] += 0.004                            # inside the cent
    assert C.reconcile_seed(near, df)["ok"] is True
    gone = copy.deepcopy(seed)
    gone["closes"] = [["1999-01-0%d" % (i % 9 + 1), 1.0] for i in range(41)]
    st2 = C.live_state("XBI", df, sessions=SESSIONS_2026, seed=gone)
    assert st2["state"] == C.STALE and st2["reason"] == C.SEED_NO_OVERLAP
    tr = copy.deepcopy(seed)
    tr["basis"] = C.BASIS_TOTAL_RETURN
    assert C.live_state("XBI", df, sessions=SESSIONS_2026, seed=tr)["state"] == C.STALE


def test_seed_file_refuses_a_rules_version_that_does_not_match_its_basis(tmp_path):
    _, seed = _seed_at("XBI", date(2026, 12, 15))
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"etfs": {"xbi": seed}}))
    assert C.load_seed_file(p)["XBI"]["seed_date"] == "2026-12-15"
    seed["basis"] = C.BASIS_TOTAL_RETURN
    p.write_text(json.dumps({"etfs": {"XBI": seed}}))
    with pytest.raises(ValueError):
        C.load_seed_file(p)


def test_seed_keeps_state_the_short_cache_cannot_see():
    """A seed carries an entry older than the live window: the roll keeps it (the reason seeds exist)."""
    df = flat_frame([100.0 + 0.1 * i for i in range(400)])
    seed = json.loads(json.dumps(C.seed_from_run("ZZZ", C.run(df.iloc[:300]))))
    assert seed["state"] == C.ACTIVE
    live = df.iloc[260:]                                       # 140 bars: too short to recompute
    sess = [d.date() for d in live.index]
    assert C.live_state("ZZZ", live, sessions=sess)["state"] == C.NO_HISTORY
    st = C.live_state("ZZZ", live, sessions=sess, seed=seed)
    assert st["state"] == C.ACTIVE and st["entry_date"] == seed["entry_date"] and st["seeded"] is True


# ── industry map (§1.5, HIS ANSWERS: closest fund only after holdings verification) ────────────────────────────
def test_real_map_loads_and_nothing_qualifies_until_holdings_are_verified():
    imap = C.load_industry_map()
    assert imap and all(r["holdings"] == C.HOLDINGS_UNVERIFIED for r in imap.values())
    states = {"XBI": {"state": C.ACTIVE}}
    q = C.industry_qualifies("Biotechnology", imap, states)
    assert q["qualified"] is False and q["reason"] == "fund holdings not verified" and q["etf"] == "XBI"
    assert C.industry_qualifies("Trucking", imap, states)["reason"] == "no industry ETF"
    assert C.industry_qualifies("Packaged Foods", imap, states)["state"] == C.NO_ETF        # unlisted
    for r in imap.values():
        assert r["etf"] not in ("XLK", "XLV", "XLF", "XLE", "XLI", "XLY", "XLP", "XLU", "XLB", "XLRE", "XLC")


def _map(tmp_path, rows):
    p = tmp_path / "m.json"
    p.write_text(json.dumps({"rows": rows}))
    return p


def _row(**kw):
    r = {"label": "Biotechnology", "etf": "XBI", "alternative": None, "in_paper": True, "holdings": "verified",
         "note": "", "reviewed_at": "2026-12-24"}
    r.update(kw)
    return r


def test_verified_row_qualifies_only_when_its_etf_is_active(tmp_path):
    imap = C.load_industry_map(_map(tmp_path, [_row()]))
    assert C.industry_qualifies("Biotechnology", imap, {"XBI": {"state": C.ACTIVE}})["qualified"] is True
    for s in (C.INACTIVE, C.STALE, C.NO_HISTORY):
        q = C.industry_qualifies("Biotechnology", imap, {"XBI": {"state": s, "reason": "r"}})
        assert q["qualified"] is False
    assert C.industry_qualifies("Biotechnology", imap, {})["qualified"] is False


@pytest.mark.parametrize("bad", [
    _row(etf="XLV", in_paper=True),                      # sector SPDR as a stand-in
    _row(alternative="XLK"),                             # ... or as the alternative
    _row(in_paper=False),                                # flag disagrees with the paper list
    _row(etf="IHI", in_paper=True),
    _row(reviewed_at=None),                              # verified without a review date
    _row(holdings="maybe"),
])
def test_map_refuses_bad_rows(tmp_path, bad):
    with pytest.raises(ValueError):
        C.load_industry_map(_map(tmp_path, [bad]))


def test_map_refuses_duplicates_and_missing_fields(tmp_path):
    with pytest.raises(ValueError):
        C.load_industry_map(_map(tmp_path, [_row(), _row()]))
    r = _row()
    del r["note"]
    with pytest.raises(ValueError):
        C.load_industry_map(_map(tmp_path, [r]))


# ── total-return index (§1.3) ──────────────────────────────────────────────────────────────────────────────────
def test_total_return_index_hand_case_and_dollar_conversion():
    df = flat_frame([100.0, 101.0, 99.0])
    d2 = df.index[2].date().isoformat()
    out = T.total_return_index(df, [{"ex_date": d2, "amount": 1.0, "currency": "USD"}])
    t = out["frame"]["close"].tolist()
    assert t == pytest.approx([100.0, 101.0, 101.0 * 100.0 / 101.0])
    assert out["complete"] is True and out["applied"] == 1
    assert out["frame"]["price_close"].tolist() == [100.0, 101.0, 99.0]
    assert T.to_dollars(t[2], 99.0, t[2]) == pytest.approx(99.0)
    assert T.to_dollars(50.0, 99.0, 100.0) == pytest.approx(49.5)
    assert T.to_dollars(None, 99.0, 100.0) is None and T.to_dollars(1.0, 99.0, 0.0) is None
    st = T.state_in_dollars({"close": 100.0, "upper_band": 110.0, "stop_next_session": None, "state": "active"},
                            99.0, 100.0)
    assert st["upper_band"] == pytest.approx(108.9) and st["stop_next_session"] is None and st["state"] == "active"


def test_total_return_index_refuses_what_it_cannot_place():
    df = flat_frame([100.0, 101.0, 99.0])
    d1 = df.index[1].date().isoformat()
    out = T.total_return_index(df, [{"ex_date": d1, "amount": 1.0, "currency": "CAD"},
                                    {"ex_date": d1, "amount": 1.0}])
    assert out["dropped_non_usd"] == 2 and out["complete"] is False
    assert out["frame"]["close"].tolist() == pytest.approx([100.0, 101.0, 99.0])
    out2 = T.total_return_index(df, [{"ex_date": "not-a-date", "amount": 1.0, "currency": "USD"}])
    assert out2["malformed"] == 1 and out2["complete"] is False
    hole = df.drop(df.index[1])                                 # ex-date inside the bars, on a day with no bar
    out2b = T.total_return_index(hole, [{"ex_date": d1, "amount": 1.0, "currency": "USD"}])
    assert out2b["unplaced"] == [d1] and out2b["complete"] is False
    out3 = T.total_return_index(df, [{"ex_date": d1, "amount": 15.0, "currency": "USD"}])
    assert out3["specials"] and out3["specials"][0]["ex_date"] == d1
    out4 = T.total_return_index(df, [{"ex_date": d1, "amount": 5.0, "currency": "USD"}])
    assert out4["specials"] == []


def test_channel_on_the_total_return_index_runs_and_converts():
    df = frame("XOP")
    d = df.index[-30].date().isoformat()
    out = T.total_return_index(df, [{"ex_date": d, "amount": 1.0, "currency": "USD"}])
    st = C.live_state("XOP", out["frame"], sessions=SESSIONS_2026, basis=C.BASIS_TOTAL_RETURN)
    assert st["rules_version"] == C.RULES_VERSION[C.BASIS_TOTAL_RETURN]
    t_last, c_last = float(out["frame"]["close"].iloc[-1]), float(df["close"].iloc[-1])
    shown = T.state_in_dollars(st, c_last, t_last)
    assert shown["close"] == pytest.approx(c_last, abs=1e-3)


# ── the seed script: dry run by default, refuses without the §6.0 list ────────────────────────────────────────
def _panel(tmp_path, closes, split=None):
    import gzip
    import numpy as np
    root = tmp_path / "panel_root"
    (root / "panel").mkdir(parents=True)
    (root / "massive").mkdir()
    days = [d.date().isoformat() for d in pd.bdate_range("2024-01-01", periods=len(closes))]
    c = np.array([closes], dtype=np.float32)
    np.save(root / "panel" / "c.npy", c)
    np.save(root / "panel" / "o.npy", c)
    (root / "panel" / "sessions.json").write_text(json.dumps(days))
    (root / "panel" / "symbols.json").write_text(json.dumps(["XBI"]))
    with gzip.open(root / "massive" / "splits.json.gz", "wt") as f:
        json.dump({"splits": {"XBI": [split] if split else []}}, f)
    return root, days


def test_seed_script_dry_run_writes_nothing_and_write_needs_the_data_check(tmp_path, capsys):
    import scripts.antonacci_seed as S
    closes = [100.0 + 0.05 * i for i in range(300)]
    root, days = _panel(tmp_path, closes)
    out = tmp_path / "seed.json"
    assert S.main(["--panel", str(root), "--as-of", days[-1], "--etfs", "XBI"]) == 0
    assert not out.exists() and "DRY RUN" in capsys.readouterr().out
    assert S.main(["--panel", str(root), "--as-of", days[-1], "--etfs", "XBI", "--write", "--out", str(out)]) == 2
    assert not out.exists()
    chk = tmp_path / "check.json"
    chk.write_text(json.dumps({}))
    assert S.main(["--panel", str(root), "--as-of", days[-1], "--etfs", "XBI", "--data-check", str(chk),
                   "--write", "--out", str(out)]) == 0
    seeds = C.load_seed_file(out)
    assert seeds["XBI"]["seed_date"] == days[-1] and seeds["XBI"]["source_hashes"]["data_check"]


def test_seed_script_refuses_an_unexplained_jump_and_applies_splits(tmp_path):
    import scripts.antonacci_seed as S
    closes = [100.0] * 150 + [50.0] * 150                       # a 2:1 split printed, not adjusted
    root, days = _panel(tmp_path, closes)
    chk = tmp_path / "check.json"
    chk.write_text(json.dumps({}))
    out = tmp_path / "seed.json"
    args = ["--panel", str(root), "--as-of", days[-1], "--etfs", "XBI", "--data-check", str(chk), "--write",
            "--out", str(out)]
    assert S.main(args) == 3 and not out.exists()
    chk.write_text(json.dumps({"rows": [{"symbol": "XBI", "date": days[150], "ratio": 0.5, "cls": "market_day",
                                          "why": "t"}]}))
    assert S.main(args) == 0 and out.exists()
    out.unlink()
    root2, _ = _panel(tmp_path / "b", closes, split={"execution_date": days[150], "split_from": 1, "split_to": 2})
    chk.write_text(json.dumps({}))
    assert S.main(["--panel", str(root2)] + args[2:]) == 0
    assert C.load_seed_file(out)["XBI"]["closes"][0][1] == pytest.approx(50.0)


# ── refix 2026-12-24: null closes, total-return units, D3 rows, total-return seeds, WP-H's data check ──────────
def _doc_with_close(sym, i, value):
    doc = copy.deepcopy(BARS[sym])
    doc["bars"][i]["close"] = value
    cl = B.closed(B.frame_from_doc(doc))
    assert cl["partial"] is None
    return cl["closed"]


@pytest.mark.parametrize("value", [None, float("nan")])
def test_null_last_close_is_not_a_bar_and_reads_stale(value):
    df = _doc_with_close("XBI", -1, value)
    assert len(df) == len(frame("XBI"))                          # the house path keeps the row
    st = C.live_state("XBI", df, sessions=SESSIONS_2026)
    assert st["state"] == C.STALE and not C.qualifies(st)
    assert st["as_of"] == "2026-12-23" and "older than the session" in st["reason"]


@pytest.mark.parametrize("value", [None, float("nan"), float("inf")])
def test_null_close_inside_last_40_reads_like_a_deleted_row(value):
    df = _doc_with_close("XBI", -10, value)
    st = C.live_state("XBI", df, sessions=SESSIONS_2026)
    gone = C.live_state("XBI", frame("XBI").drop(frame("XBI").index[-10]), sessions=SESSIONS_2026)
    assert st["state"] == gone["state"] == C.STALE
    assert st["gappy_last_40"] is True and st["reason"] == gone["reason"]
    assert "missing session" in st["reason"]


def test_null_closes_do_not_count_toward_warmup():
    df = frame("XBI").iloc[-253:].copy()
    assert C.live_state("XBI", df, sessions=SESSIONS_2026)["state"] in (C.ACTIVE, C.INACTIVE)
    df.iloc[0, df.columns.get_loc("close")] = float("nan")         # 252 real bars left
    assert C.live_state("XBI", df, sessions=SESSIONS_2026)["state"] == C.NO_HISTORY
    allnan = frame("XBI").copy()
    allnan["close"] = float("nan")
    st = C.live_state("XBI", allnan, sessions=SESSIONS_2026)
    assert st["state"] == C.NO_HISTORY and st["as_of"] is None


def _tri_xbi(n_divs=3):
    df = frame("XBI")
    days = [df.index[-k].date().isoformat() for k in (120, 60, 3)][:n_divs]
    return df, [{"ex_dividend_date": d, "cash_amount": 1.5, "currency": "USD", "ticker": "XBI"} for d in days]


def test_state_in_dollars_converts_the_fill_open_with_its_own_days_ratio():
    df, divs = _tri_xbi()
    out = T.total_return_index(df, divs)
    assert out["applied"] == 3 and out["complete"] is True
    trf = out["frame"]
    st = C.live_state("XBI", trf, sessions=SESSIONS_2026, basis=C.BASIS_TOTAL_RETURN)
    ev = st["last_event"]
    assert ev is not None and ev["fill_date"] is not None
    fd = next(x for x in df.index if x.date().isoformat() == ev["fill_date"])
    printed_open = float(df.loc[fd, "open"])
    assert abs(ev["fill_open"] - printed_open) > 1.0                  # on T it is NOT dollars
    shown = T.state_in_dollars(st, float(df["close"].iloc[-1]), float(trf["close"].iloc[-1]), tri_frame=trf)
    assert shown["last_event"]["fill_open"] == pytest.approx(printed_open, abs=1e-3)
    assert float(trf.loc[fd, "price_open"]) == printed_open
    # negative: today's ratio is the wrong one for a past fill day
    wrong = T.to_dollars(ev["fill_open"], float(df["close"].iloc[-1]), float(trf["close"].iloc[-1]))
    assert abs(wrong - printed_open) > 0.01
    # negative: without the frame an index-unit open is never shown as dollars
    bare = T.state_in_dollars(st, float(df["close"].iloc[-1]), float(trf["close"].iloc[-1]))
    assert bare["last_event"]["fill_open"] is None
    assert st["last_event"]["fill_open"] == ev["fill_open"]            # the input is not mutated


def test_fetch_rows_are_read_through_the_adapter():
    df, divs = _tri_xbi()
    a = T.total_return_index(df, divs)
    b = T.total_return_index(df, [{"ex_date": d["ex_dividend_date"], "amount": d["cash_amount"], "currency": "USD"}
                                  for d in divs])
    assert a["applied"] == b["applied"] == 3 and a["dropped_non_usd"] == 0 and a["malformed"] == 0
    assert a["frame"]["close"].tolist() == b["frame"]["close"].tolist()
    # negatives: a row with no amount is malformed (not "non-USD"); disagreeing spellings are malformed
    c = T.total_return_index(df, [{"ex_dividend_date": divs[0]["ex_dividend_date"], "currency": "USD"}])
    assert c["malformed"] == 1 and c["dropped_non_usd"] == 0 and c["complete"] is False
    d = T.total_return_index(df, [dict(divs[0], amount=9.0)])
    assert d["malformed"] == 1 and d["applied"] == 0
    e = T.total_return_index(df, [dict(divs[0], currency="CAD")])
    assert e["dropped_non_usd"] == 1 and e["complete"] is False


def test_out_of_range_ex_dates_change_nothing_and_keep_the_index_complete():
    df, divs = _tri_xbi()
    first, last = df.index[0].date(), df.index[-1].date()
    extra = [{"ex_dividend_date": "2015-12-21", "cash_amount": 0.3, "currency": "USD"},
             {"ex_dividend_date": first.isoformat(), "cash_amount": 0.3, "currency": "USD"},
             {"ex_dividend_date": (last + timedelta(days=5)).isoformat(), "cash_amount": 0.3, "currency": "USD"}]
    base = T.total_return_index(df, divs)
    out = T.total_return_index(df, divs + extra)
    assert out["complete"] is True and len(out["out_of_range"]) == 3 and out["applied"] == 3
    assert out["frame"]["close"].tolist() == base["frame"]["close"].tolist()
    # negative: an in-range ex-date with no bar still makes the index incomplete
    holed = df.drop(df.index[-60])
    assert T.total_return_index(holed, divs)["complete"] is False


def test_total_return_seed_survives_the_cache_rolling():
    df, divs = _tri_xbi()
    divs = [{"ex_dividend_date": df.index[30].date().isoformat(), "cash_amount": 2.0, "currency": "USD"}] + divs
    cut = df[[x.date() <= date(2026, 12, 15) for x in df.index]]
    seed_res = C.run(T.total_return_index(cut, divs)["frame"])
    seed = json.loads(json.dumps(C.seed_from_run("XBI", seed_res, basis=C.BASIS_TOTAL_RETURN)))
    rolled = df.iloc[60:]                                       # the cache no longer starts where the seed began
    assert C.reconcile_seed(seed, T.total_return_index(rolled, divs)["frame"])["ok"] is False   # unanchored: refused
    anc = T.seed_anchor(seed, rolled)
    assert anc is not None and anc[0] == date(2026, 12, 15)
    trf = T.total_return_index(rolled, divs, anchor=anc)
    assert trf["anchored"] is True and C.reconcile_seed(seed, trf["frame"])["ok"] is True
    st = C.live_state("XBI", trf["frame"], sessions=SESSIONS_2026, seed=seed, basis=C.BASIS_TOTAL_RETURN)
    full = C.live_state("XBI", T.total_return_index(df, divs)["frame"], sessions=SESSIONS_2026, seed=seed,
                        basis=C.BASIS_TOTAL_RETURN)
    assert st["seeded"] is True and st["state"] in (C.ACTIVE, C.INACTIVE)
    assert st["state"] == full["state"] and st["entry_date"] == full["entry_date"]
    # negatives: a price seed gets no anchor; an anchor day that is not a bar refuses; a wrong seed still refuses
    assert T.seed_anchor(dict(seed, basis=C.BASIS_PRICE), rolled) is None
    with pytest.raises(ValueError):
        T.total_return_index(rolled, divs, anchor=(date(2026, 12, 25), 100.0))
    bad = copy.deepcopy(seed)
    bad["closes"][3][1] *= 1.01
    trb = T.total_return_index(rolled, divs, anchor=T.seed_anchor(bad, rolled))
    assert C.reconcile_seed(bad, trb["frame"])["ok"] is False


# ── the seed script reads WP-H's review file as written ─────────────────────────────────────────────────────────
H_CHECK = Path("/Users/ajay/clinet-test/eod-audits/research/2026-12-24_antonacci/jumps_reviewed.json")


def _h_doc(**kw):
    d = {"reviewed_at": "2026-12-24", "reviewer": "t", "source_sha_note": "t", "rule": "t", "rows": [],
         "inferred_splits": [], "left_out": [], "series_start": []}
    d.update(kw)
    return d


def _run_seed(tmp_path, closes, doc, *extra):
    import scripts.antonacci_seed as S
    root, days = _panel(tmp_path, closes)
    chk = tmp_path / "check.json"
    chk.write_text(json.dumps(doc))
    out = tmp_path / "seed.json"
    code = S.main(["--panel", str(root), "--as-of", days[-1], "--etfs", "XBI", "--data-check", str(chk),
                   "--write", "--out", str(out)] + list(extra))
    return code, out, days


@pytest.mark.skipif(not H_CHECK.exists(), reason="WP-H's review file is not on this machine")
def test_wp_h_file_parses_with_every_key_read():
    import scripts.antonacci_seed as S
    doc = json.loads(H_CHECK.read_text())
    chk = S.parse_data_check(doc)
    assert chk["series_start"]["GDX"] == date(2006, 5, 22) and chk["series_start"]["IHI"] == date(2006, 5, 5)
    assert {s for s in chk["inferred"]} == {"XHE", "XSW", "XTN", "XHS", "MTK"}
    assert all(x["split_to"] == 2.0 for v in chk["inferred"].values() for x in v)
    assert chk["left_out"]["XNTK"] == date(2018, 12, 24)
    assert "2020-03-09" in chk["explained"]["XLE"]


@pytest.mark.parametrize("bad", [
    {"exclude_from": {"XBI": "2024-01-01"}},                    # the old invented key: unknown now, refused
    {"explained": {"XBI": ["2024-01-01"]}},
    _h_doc(extra_key=1),
    _h_doc(rows=[{"symbol": "XBI", "date": "2024-01-01", "cls": "market_day", "colour": "red"}]),
    _h_doc(rows=[{"symbol": "XBI", "date": "2024-01-01", "cls": "looks_fine"}]),
    _h_doc(rows=[{"symbol": "XBI", "cls": "market_day"}]),
    _h_doc(series_start=[{"symbol": "XBI", "start": "May 2006"}]),
    _h_doc(inferred_splits=[{"symbol": "XBI", "date": "2024-01-01", "factor": 0}]),
    _h_doc(inferred_splits=[{"symbol": "XBI", "date": "2024-01-01", "factor": 1.0}]),
    _h_doc(inferred_splits=[{"symbol": "XBI", "date": "2024-01-01", "factor": "two"}]),
])
def test_seed_script_refuses_a_data_check_it_does_not_fully_read(tmp_path, bad):
    import scripts.antonacci_seed as S
    with pytest.raises(S.DataCheckError):
        S.parse_data_check(bad)
    code, out, _ = _run_seed(tmp_path, [100.0 + 0.05 * i for i in range(300)], bad, "--split-variant", "inferred")
    assert code == 2 and not out.exists()


def test_seed_script_series_start_cuts_a_reused_ticker(tmp_path):
    closes = [30.0] * 100 + [100.0 + 0.05 * i for i in range(300)]       # another security, then the fund
    _, days = _panel(tmp_path / "probe", closes)
    reuse = _h_doc(rows=[{"symbol": "XBI", "date": days[100], "ratio": 3.33, "cls": "ticker_reuse", "why": "t"}])
    code, out, _ = _run_seed(tmp_path / "a", closes, reuse)
    assert code == 3 and not out.exists()                             # reuse alone explains nothing
    ok = _h_doc(rows=reuse["rows"], series_start=[{"symbol": "XBI", "start": days[100], "why": "t"}])
    code, out, _ = _run_seed(tmp_path / "b", closes, ok)
    assert code == 0
    row = C.load_seed_file(out)["XBI"]
    assert row["series_start"] == days[100] and row["bars_seen"] == 300
    assert min(c for _, c in row["closes"]) > 100.0


def test_seed_script_inferred_split_needs_his_variant_and_applies_it(tmp_path):
    closes = [100.0] * 150 + [50.0 + 0.01 * i for i in range(150)]
    _, days = _panel(tmp_path / "probe", closes)
    doc = _h_doc(rows=[{"symbol": "XBI", "date": days[150], "ratio": 0.5, "cls": "split_not_on_file", "why": "t"}],
                 inferred_splits=[{"symbol": "XBI", "date": days[150], "factor": 2.0, "evidence": "t"}])
    code, out, _ = _run_seed(tmp_path / "a", closes, doc)
    assert code == 2 and not out.exists()                             # HIS CALL B3: no default variant
    code, out, _ = _run_seed(tmp_path / "b", closes, doc, "--split-variant", "inferred")
    assert code == 0
    row = C.load_seed_file(out)["XBI"]
    assert row["inferred_splits_applied"] == [days[150]] and row["left_out_from"] is None
    assert json.loads(out.read_text())["split_variant"] == "inferred"
    code, out, _ = _run_seed(tmp_path / "c", closes, doc, "--split-variant", "strict")
    assert code == 0                                                   # strict: left out from the row's date
    assert "XBI" not in C.load_seed_file(out)                          # 150 bars left: no seed
    # negative: an inferred split on a day with a split on file refuses (never applied twice)
    import gzip
    import scripts.antonacci_seed as S
    root, _ = _panel(tmp_path / "d", closes, split={"execution_date": days[150], "split_from": 1, "split_to": 2})
    chk = tmp_path / "d" / "check.json"
    chk.write_text(json.dumps(doc))
    assert S.main(["--panel", str(root), "--as-of", days[-1], "--etfs", "XBI", "--data-check", str(chk),
                   "--split-variant", "inferred"]) == 2


def test_seed_script_left_out_cuts_later_bars(tmp_path):
    closes = [100.0 + 0.05 * i for i in range(300)] + [60.0] * 20
    _, days = _panel(tmp_path / "probe", closes)
    doc = _h_doc(rows=[{"symbol": "XBI", "date": days[300], "ratio": 0.4, "cls": "unexplained", "why": "t"}])
    code, out, _ = _run_seed(tmp_path / "a", closes, doc)
    assert code == 3                                                   # unexplained without left_out blocks
    doc["left_out"] = [{"symbol": "XBI", "from": days[300], "why": "t"}]
    code, out, _ = _run_seed(tmp_path / "b", closes, doc)
    assert code == 0
    row = C.load_seed_file(out)["XBI"]
    assert row["last_bar"] == days[299] and row["left_out_from"] == days[300] and row["stale_at_as_of"] is True
