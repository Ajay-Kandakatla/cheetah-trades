"""Antonacci "Top 10 to watch" (2026-12-25): `sepa.antonacci.top_watch`. NEGATIVE cases say NEGATIVE.

Every input is synthetic (made-up tickers and prices; the cyber names are read from the app's own theme list). The setup
rows go through SEPA Short Term's real `cross.decide` and `filters.cap`, so the codes and words are the shipped ones.
"""
from __future__ import annotations

import ast
import copy
import json
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd
import pytest

from sepa import deal_status as DS
from sepa.antonacci import candidates as CAND
from sepa.antonacci import channel as C
from sepa.antonacci import momentum as M
from sepa.antonacci import top_watch as T
from sepa.short_term import cross as X
from sepa.short_term import deals as D
from sepa.short_term import filters as F
from sepa.short_term import rules as R

BACKEND = Path(__file__).resolve().parents[1]
LAST = date(2026, 12, 24)
AT = datetime(2026, 12, 25, 15, 0, tzinfo=timezone.utc)
SESSIONS = [d.date() for d in pd.bdate_range(end=pd.Timestamp(LAST), periods=300)]
BIO, CHIP = "Biotechnology", "Semiconductors"
PIVOT, STOP, CLOSE = 102.0, 96.0, 100.0
NO_CODE_PART = "no volatility contraction"            # a detector part SEPA Short Term serves with no code


# ── builders ─────────────────────────────────────────────────────────────────────────────────────────────────────
def frame(gain, volume=1_000_000, sessions=SESSIONS):
    """Closed bars ending at CLOSE whose 12-1 is exactly `gain`."""
    c = [CLOSE] * len(sessions)
    for i in range(len(sessions) - M.lookback_sessions()):
        c[i] = CLOSE / (1 + gain)
    return pd.DataFrame({"open": c, "high": c, "low": c, "close": c, "volume": [volume] * len(c)},
                        index=pd.DatetimeIndex(pd.to_datetime(sessions)))


def mom(sym, gain):
    return M.series_momentum(sym, frame(gain), SESSIONS)


SPY = mom("SPY", 0.05)


def fund(sym, gain=0.20, state=C.ACTIVE):
    return {"state": {"state": state, "entry_date": "2026-11-30"}, "momentum": mom(sym, gain)}


def funds(**over):
    return {**{f: fund(f) for f in T.FUNDS}, **over}


def cx(state=X.NOT_CROSSED, close=CLOSE, pivot=PIVOT, stop=STOP, failed=None, ago=None):
    entry = close if state == X.CROSSED else pivot
    return {"state": state, "first_cross": "2026-12-01", "sessions_ago": ago, "pivot": pivot, "stop": stop,
            "touched_on": "2026-12-20", "stop_broken_on": "2026-12-20", "lost_since_on": None, "last_close": close,
            "dist_pct": (close / pivot - 1) * 100, "ext_r": (close - pivot) / (pivot - stop),
            "stop_pct": (entry - stop) / entry * 100, "stop_valid": pivot > stop,
            "breakout_vol": {"known": True, "ratio": 2.0}, "holds_failed_breakout": failed}


TOO_FAR = "too far below the buy level (over 5%)"
FAILED = {"first_cross": "2026-11-04", "failed_on": "2026-11-05"}


def setup(rule="SST-5W", blockers=(), deal=None, regime=F.REGIME_OK, trend=None, tags=(), row_text=None, **cross):
    """One served SEPA Short Term row: decide, cap and the served `deal` block, as `short_term.build.serve` does."""
    c = cx(**cross)
    state, reasons = X.decide(c, complete=not blockers, blockers=list(blockers))
    row = {"rule": rule, "state": state, "pivot": c["pivot"], "stop": c["stop"], "cross": c, "reasons": reasons,
           "tags": list(tags), "facts": {"pivot_set_on": "2026-12-18"}, "last_close": c["last_close"], "trend200": trend or {}}
    d = {"status": deal or D.NOT_CHECKED, "row_text": row_text}
    out = F.cap(row, d, regime)
    chk = out["deal_check"]
    out["deal"] = {"status": d["status"], "check": chk["status"], "check_text": chk["text"]}
    out["_section"] = "1"
    return out


def run(stocks, **kw):
    """`stocks` = {symbol: (label, gain, [rows])}. Returns (reply, the load calls)."""
    calls = []
    frames = kw.pop("frames", {})

    def load(syms):
        calls.append(list(syms))
        return {s: frames.get(s, frame(stocks[s][1])) for s in syms if s in stocks}

    base = dict(scan_rows=[{"symbol": s, "industry": v[0]} for s, v in stocks.items()], load=load, session=LAST,
                sessions=SESSIONS, spy=SPY, funds=funds(), sst_rows={s: v[2] for s, v in stocks.items()},
                market={"state": F.REGIME_OK}, deal_checks=[], at=AT)
    base.update(kw)
    r = T.build(**base)
    json.dumps(r, allow_nan=False)                                       # NaN is never served, in any test
    assert r["pool_n"] == r["n_ready"] + r["n_almost"] + sum(r["dropped"].values())
    assert set(r) == {"as_of", "rows", "n_ready", "n_almost", "market", "pool_n", "dropped", "groups", "reason",
                      "text"}
    return r, calls


def one(row, **kw):
    return run({"AAA": (BIO, 0.30, [row])}, **kw)[0]


def syms(r):
    return [x["symbol"] for x in r["rows"]]


FAR = dict(close=92.0)                                                    # outside the near-pivot window, stop intact


# ── the row ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_ready_row_carries_the_setups_own_levels():
    r = one(setup())
    (x,) = r["rows"]
    assert x == {"rank": 1, "symbol": "AAA", "group": "Biotech", "fund": "XBI", "group_source": "house industry label",
                 "group_note": "our industry label, not the fund's verified holdings", "close": CLOSE,
                 "buy_above": PIVOT, "stop": STOP, "risk_pct": 5.88, "to_go_pct": 2.0,
                 "mom_12_1": pytest.approx(0.30), "setup": R.RULES["SST-5W"]["title"], "rule": "SST-5W",
                 "setup_state": "ready", "status": "ready", "missing": None, "deal_ok": False, "deal_text": "deal not checked",
                 "split_ok": False, "split_text": "split history not proven", "tag": "Check deal", "caution": None,
                 "holding": ["setup done", "deal not checked", "splits not proven", "Treasury-bill rate not loaded",
                             "fund holdings not verified"],
                 "bill_ok": False, "bill_text": "Treasury-bill rate not loaded",
                 "holdings_ok": False, "holdings_text": "fund holdings not verified"}
    assert (r["as_of"], r["n_ready"], r["n_almost"], r["pool_n"]) == ("2026-12-24", 1, 0, 1)
    assert r["reason"] is None and r["text"] == T.FOOTER


def test_the_split_words_need_a_true_proof():
    assert one(setup(), split_proof=lambda s: s == "AAA")["rows"][0]["split_text"] == "split history proven"
    for not_true in (None, False, "yes", 1):
        assert one(setup(), split_proof=lambda s: not_true)["rows"][0]["split_text"] == "split history not proven"


# ── order and the cap ────────────────────────────────────────────────────────────────────────────────────────────
def test_order_ready_first_then_momentum_then_symbol():
    r, _ = run({"HOT": (BIO, 3.0, [setup(**FAR)]), "BBB": (BIO, 0.40, [setup()]), "AAA": (CHIP, 0.40, [setup()]),
                "CCC": (BIO, 0.90, [setup()]), "WARM": (BIO, 1.0, [setup(**FAR)])})
    assert syms(r) == ["CCC", "AAA", "BBB", "HOT", "WARM"]
    assert [x["rank"] for x in r["rows"]] == [1, 2, 3, 4, 5]
    assert [x["status"] for x in r["rows"]] == ["ready"] * 3 + ["almost"] * 2


def test_at_most_ten_and_the_counts_are_before_the_cut():
    r, _ = run({f"S{i:02d}": (BIO, 0.10 + i / 100, [setup()]) for i in range(13)})
    assert len(r["rows"]) == T.MAX_ROWS == 10 and r["n_ready"] == 13
    assert syms(r) == [f"S{i:02d}" for i in range(12, 2, -1)]


def test_NEGATIVE_the_list_is_never_padded():
    r, _ = run({"AAA": (BIO, 0.30, [setup()]), "LOW": (BIO, 0.01, [setup()]), "NOSET": (BIO, 0.50, [])})
    assert syms(r) == ["AAA"]
    assert r["dropped"] == {T.D_UNDER_SPY: 1, T.D_NO_SETUP: 1}


# ── the group and its fund ───────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("read,why", [
    (fund("XBI", state=C.INACTIVE), T.D_FUND_NO_TREND),
    (fund("XBI", gain=0.04), T.D_FUND_UNDER_SPY),
    (fund("XBI", gain=0.05), T.D_FUND_UNDER_SPY),                          # equal is not above
    (fund("XBI", state=C.STALE), T.D_FUND_NOT_READ),
    (fund("XBI", state=C.NO_HISTORY), T.D_FUND_NOT_READ),
    ({"state": {"state": C.ACTIVE}, "momentum": None}, T.D_FUND_NOT_READ),
    (None, T.D_FUND_NOT_READ),
])
def test_NEGATIVE_a_fund_that_does_not_pass_drops_its_whole_group(read, why):
    r, calls = run({"AAA": (BIO, 9.0, [setup()]), "CHP": (CHIP, 0.30, [setup()])}, funds=funds(XBI=read))
    assert syms(r) == ["CHP"] and r["dropped"] == {why: 1}
    g = {x["fund"]: x for x in r["groups"]}
    assert (g["XBI"]["listed"], g["XBI"]["reason"], g["XBI"]["n"]) == (False, why, 1)
    assert g["XSD"]["listed"] is True and g["XSD"]["reason"] is None
    assert calls == [["CHP"]]                                             # one find; a dropped group is never read


def test_NEGATIVE_a_fund_on_another_window_is_not_compared():
    other = dict(fund("XBI"), momentum=M.series_momentum("XBI", frame(0.5, sessions=SESSIONS[:-1]), SESSIONS[:-1]))
    assert one(setup(), funds=funds(XBI=other))["dropped"] == {T.D_FUND_NOT_READ: 1}


def test_a_cyber_name_uses_the_theme_list_and_BUG_never_a_software_fund():
    from supply_demand.sectors import SECTOR_BY_ID
    roster = SECTOR_BY_ID["cybersecurity"]["sp_tickers"]
    name = roster[0]
    r, _ = run({name: ("Software - Infrastructure", 0.30, [setup()]), "SOFT": ("Software - Infrastructure", 9.0,
                                                                              [setup()])})
    (x,) = r["rows"]
    assert (x["symbol"], x["group"], x["fund"], x["group_source"]) == (name, "Cybersecurity", "BUG",
                                                                       "house theme list")
    assert x["group_note"] == "our theme list, not the fund's verified holdings"
    assert r["pool_n"] == 1                                               # a software label alone is no group here
    assert T.theme_symbols() == frozenset(roster) and "IGV" not in T.FUNDS
    r, _ = run({name: (BIO, 0.30, [setup()])}, funds=funds(BUG=fund("BUG", state=C.INACTIVE)))
    assert r["rows"] == [] and r["dropped"] == {T.D_FUND_NO_TREND: 1}     # the theme list wins over the label


def test_the_theme_list_is_read_and_never_copied(monkeypatch):
    from supply_demand import sectors as S
    monkeypatch.setitem(S.SECTOR_BY_ID, "cybersecurity", {"sp_tickers": ["ZZZT"]})
    assert T.group_of("ZZZT", None, T.theme_symbols())["fund"] == "BUG"
    assert not {s["sp_tickers"][0] for s in S.SECTORS if s["id"] == "cybersecurity"} & set(
        Path(T.__file__).read_text(encoding="utf-8").replace('"', " ").split())


def test_NEGATIVE_funds_unknown_labels_and_repeats_are_not_in_the_pool():
    rows = [{"symbol": "AAA", "industry": BIO}, {"symbol": "aaa", "industry": CHIP}, {"symbol": "ETFX", "industry": BIO,
            "is_etf": True}, {"symbol": "XBI", "industry": BIO}, {"symbol": "TOY", "industry": "Leisure"},
            {"symbol": "NOLAB"}, {"industry": BIO}, None]
    assert {k: v["fund"] for k, v in T.pool(rows).items()} == {"AAA": "XBI"}


# ── the stock ────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("fr,why", [
    (frame(0.05), T.D_UNDER_SPY), (frame(-0.2), T.D_UNDER_SPY),
    (frame(0.30, volume=1_000), T.D_VOL_LOW),
    (frame(0.30, volume=float("nan")), T.D_VOL_UNKNOWN),
    (frame(0.30).iloc[-100:], T.D_NO_MOM), (frame(0.30).iloc[:-1], T.D_NO_MOM),
    (frame(0.30).iloc[:0], T.D_NO_BARS), (None, T.D_NO_BARS),
])
def test_NEGATIVE_a_stock_that_fails_its_own_read_is_not_listed(fr, why):
    r = one(setup(), frames={"AAA": fr})
    assert r["rows"] == [] and r["dropped"] == {why: 1} and r["reason"] == T.NONE_LEFT == r["text"]


def test_the_volume_floor_is_sepa_short_terms_own(monkeypatch):
    floor = R.param("SST-F5", "min_dollar_vol")
    assert one(setup(), frames={"AAA": frame(0.30, volume=floor / CLOSE)})["n_ready"] == 1       # at the floor passes
    assert one(setup(), frames={"AAA": frame(0.30, volume=floor / CLOSE - 1)})["dropped"] == {T.D_VOL_LOW: 1}
    from sepa.short_term import build as SB
    monkeypatch.setattr(SB, "liquidity", lambda f: {"liquid": None, "known": False})
    assert one(setup())["dropped"] == {T.D_VOL_UNKNOWN: 1}


# ── ready and almost ─────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("row,missing", [
    (setup(**FAR), TOO_FAR),
    (setup(stop=80.0), "stop 21.6% away, over 10%"),
    (setup(trend={"falling": True, "price_under": True}), "under a falling 200-day"),
    (setup(failed=FAILED), "broke out 11-04, failed 11-05"),
    (setup(failed={"first_cross": "2026-11-04", "failed_on": None}), "an earlier breakout failed"),
    (setup(regime=F.REGIME_CORRECTION, **FAR), TOO_FAR),       # the market is not a reason here
])
def test_almost_is_exactly_one_coded_reason_left(row, missing):
    (x,) = one(row)["rows"]
    assert (x["status"], x["missing"], x["setup_state"]) == ("almost", missing, "watch")


@pytest.mark.parametrize("row", [
    setup(stop=80.0, **FAR), setup(failed=FAILED, **FAR),
    setup(trend={"falling": True, "price_under": True}, **FAR),
    setup(blockers=[NO_CODE_PART], **FAR), setup(blockers=[NO_CODE_PART, "volume unknown"]),
])
def test_NEGATIVE_two_reasons_left_is_not_almost(row):
    assert one(row)["dropped"] == {T.D_MANY: 1}


def test_the_distance_words_read_sepa_short_terms_own_window(monkeypatch):
    real = R.param
    monkeypatch.setattr(R, "param", lambda rid, name: 7 if name == "ready_window_pct" else real(rid, name))
    assert one(setup(**FAR))["rows"][0]["missing"] == "too far below the buy level (over 7%)"


def test_NEGATIVE_a_reason_with_no_code_is_counted_and_never_guessed_at():
    r = one(setup(blockers=[NO_CODE_PART]))
    assert r["rows"] == [] and r["dropped"] == {T.D_NO_CODE: 1}
    odd = setup(**FAR)
    odd["reasons"] = []                                                   # fields and reasons disagree: not judged
    assert one(odd)["n_almost"] == 0
    odd = setup(**FAR)
    odd["cross"] = None
    assert one(odd)["dropped"] == {T.D_NO_CODE: 1}


@pytest.mark.parametrize("row,why", [
    (setup(state=X.STOP_BROKEN), T.D_STOP_HIT),
    (setup(state=X.CROSSED, close=120.0, ago=1), T.D_EXTENDED),
    (setup(state=X.CROSSED, close=103.0, ago=20), T.D_BROKE_OUT),
    (setup(state=X.CROSSED_AND_LOST), T.D_BROKE_OUT),
    (setup(state=X.TOUCHED), T.D_TOUCHED),
])
def test_NEGATIVE_stop_hit_extended_and_broken_out_are_never_almost(row, why):
    r = one(row)
    assert r["rows"] == [] and r["dropped"] == {why: 1}


def test_NEGATIVE_a_forming_setup_is_not_listed():
    row = dict(setup(rule="SST-PP", **FAR), state="forming", state_detected="forming", state_uncapped="forming")
    assert one(row)["dropped"] == {T.D_NOT_WATCH: 1}


def test_the_best_row_is_the_cards_own_choice():
    r = one(setup(rule="SST-5W", **FAR))
    assert r["rows"][0]["status"] == "almost"
    r = run({"AAA": (BIO, 0.30, [setup(rule="SST-5W", **FAR), setup(rule="SST-CH-MID")])})[0]
    assert (r["rows"][0]["rule"], r["rows"][0]["status"]) == ("SST-CH-MID", "ready") and len(r["rows"]) == 1


# ── more than one setup on a stock ───────────────────────────────────────────────────────────────────────────────
LOST = dict(rule="SST-MO", state=X.CROSSED_AND_LOST)


def both(*rows):
    return run({"AAA": (BIO, 0.30, list(rows))})[0]


@pytest.mark.parametrize("flip", [False, True])
def test_a_broken_setup_never_hides_a_near_one_on_the_same_stock(flip):
    lost, near = setup(**LOST), setup(rule="SST-CH-MID", **FAR)
    near["_section"] = "3"                                                # sections as served: the broken row sorts first
    reads = [CAND._row_read(x, "AAA", None, [], AT, F.REGIME_OK) for x in (lost, near)]
    assert CAND._best(reads)["row"]["rule"] == "SST-MO"                   # the best row alone would drop the stock
    r = both(*((near, lost) if flip else (lost, near)))
    (x,) = r["rows"]
    assert (x["rule"], x["status"], x["missing"]) == ("SST-CH-MID", "almost", TOO_FAR) and r["dropped"] == {}


def test_a_ready_setup_still_comes_before_an_almost_one():
    first = setup(rule="SST-5W", deal=D.NO_DEAL_FOUND, **FAR)
    second = setup(rule="SST-CH-MID")
    second["_section"] = "3"
    assert [x["rule"] for x in both(first, second)["rows"]] == ["SST-CH-MID"]


def test_NEGATIVE_when_no_setup_qualifies_the_best_rows_own_reason_is_counted():
    hit = setup(rule="SST-CH-MID", state=X.STOP_BROKEN)
    hit["_section"] = "3"
    assert both(hit, setup(**LOST))["dropped"] == {T.D_BROKE_OUT: 1}


def test_the_order_is_the_cards_own_and_never_a_copy():
    rows = [setup(rule=x, **FAR) for x in ("SST-CH-MID", "SST-5W", "SST-MO")]
    reads = [CAND._row_read(x, "AAA", None, [], AT, F.REGIME_OK) for x in rows]
    got = T._in_best_order(reads)
    assert [x["row"]["rule"] for x in got] == ["SST-5W", "SST-CH-MID", "SST-MO"] and len(reads) == 3
    assert T._in_best_order([]) == []


# ── a possible split ─────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_a_possible_split_is_never_ready():
    row = setup(tags=[F.SPLIT_TEXT])
    assert {c["code"] for c in row["caps"]} == {F.C_UNCHECKED, F.C_SPLIT}
    assert CAND._row_read(row, "AAA", None, [], AT, F.REGIME_OK)["ready"] is True       # the shared read lets it by
    for x in (row, setup(tags=[F.SPLIT_TEXT], deal=D.NO_DEAL_FOUND)):
        r = one(x)
        assert r["rows"] == [] and r["dropped"] == {T.D_SPLIT: 1}
    clean = setup(rule="SST-CH-MID")
    assert [x["rule"] for x in both(row, clean)["rows"]] == ["SST-CH-MID"]              # another setup may still pass


def test_NEGATIVE_a_cap_this_list_does_not_know_is_never_ready():
    row = setup(deal=D.NO_DEAL_FOUND)
    row["caps"] = [{"code": "F9_new", "text": "something new"}]
    assert one(row)["dropped"] == {T.D_CAPPED: 1}


# ── a setup that already broke out ───────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("stop,risk", [(96.0, 6.80), (93.0, 9.71)])
@pytest.mark.parametrize("deal", [None, D.NO_DEAL_FOUND], ids=["deal not checked", "deal checked"])
def test_a_broken_out_row_carries_sepa_short_terms_own_risk(stop, risk, deal):
    row = setup(state=X.CROSSED, close=103.0, stop=stop, ago=1, deal=deal)
    (x,) = one(row)["rows"]
    assert (x["status"], x["setup_state"], x["risk_pct"]) == ("ready", "buy_ready", risk)
    assert x["risk_pct"] == round(row["stop_pct"], 2) and x["to_go_pct"] == -0.97


def test_NEGATIVE_a_broken_out_row_with_no_risk_number_is_not_listed():
    for bad in (None, float("nan")):
        row = setup(state=X.CROSSED, close=103.0, ago=1, deal=D.NO_DEAL_FOUND)
        assert one({**row, "stop_pct": bad})["dropped"] == {T.D_BAD_NUMBERS: 1}


# ── deals ────────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("status", [D.CONFIRMED_CASH, D.STOCK, D.MIXED, D.CONTESTED, D.SUSPECT, D.COMPLETED])
@pytest.mark.parametrize("far", [{}, FAR], ids=["ready", "watch"])
def test_NEGATIVE_a_known_deal_target_is_never_listed(status, far):
    assert one(setup(deal=status, **far))["dropped"] == {T.D_DEAL: 1}


def test_NEGATIVE_a_deal_on_any_of_its_rows_drops_the_name():
    r, _ = run({"AAA": (BIO, 0.30, [setup(), setup(rule="SST-CH-MID", deal=D.CONFIRMED_CASH)])})
    assert r["dropped"] == {T.D_DEAL: 1}
    only_word = setup()
    only_word["deal"]["check"] = DS.PENDING_TARGET
    assert one(only_word)["dropped"] == {T.D_DEAL: 1}


def test_a_reviewed_no_deal_name_says_so():
    x = one(setup(deal=D.NO_DEAL_FOUND))["rows"][0]
    assert x["status"] == "ready" and x["deal_text"] == DS.TEXT[DS.CLEAR_REVIEWED] and x["deal_ok"] is True


def test_a_check_in_the_tabs_own_deal_file_outranks_the_rows_not_checked_words():
    rec = {"symbol": "AAA", "result": CAND.RESULT_NO_DEAL, "checked_at": "2026-12-24T15:00:00-05:00",
           "source": "synthetic", "reviewer": "test"}
    checks = CAND.validate_deal_checks({"schema": CAND.DEAL_CHECKS_SCHEMA, "records": [rec]})
    (x,) = one(setup(), deal_checks=checks)["rows"]
    assert (x["status"], x["deal_ok"], x["deal_text"]) == ("ready", True, "no deal found as of 12-24")


@pytest.mark.parametrize("far", [{}, FAR], ids=["ready", "watch"])
def test_a_review_that_could_not_be_dated_is_said_in_sepa_short_terms_own_words(far):
    words = "deal not checked: the review of 12-25 cannot be dated against this setup (no pivot date)"
    (x,) = one(setup(row_text=words, **far))["rows"]
    assert x["deal_text"] == words and x["deal_ok"] is False
    (x,) = one(setup(**far))["rows"]
    assert x["deal_text"] == "deal not checked" and x["deal_ok"] is False
    no_cap = setup(deal=D.NO_DEAL_FOUND)                                  # no such cap on the row: the read's own words
    no_cap["deal"]["check"] = DS.NOT_CHECKED
    (x,) = one(no_cap)["rows"]
    assert x["deal_text"] == "deal not checked" and x["deal_ok"] is False


# ── what is not known ────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("kw,reason", [
    (dict(scan_rows=None), T.NO_SCAN),
    (dict(session=None), T.SESSION_NOT_KNOWN), (dict(sessions=[]), T.SESSION_NOT_KNOWN),
    (dict(sessions=SESSIONS[:-1]), T.SESSION_NOT_KNOWN),
    (dict(spy=None), T.SPY_NOT_KNOWN),
    (dict(spy=M.series_momentum("SPY", None, SESSIONS)), T.SPY_NOT_KNOWN),
    (dict(sst_rows=None), T.SST_NOT_READY),
    (dict(sst_rows=None, sst_reason="still building"), T.SST_NOT_READY + ": still building"),
])
def test_NEGATIVE_an_unknown_read_serves_no_rows_and_the_reason(kw, reason):
    r, calls = run({"AAA": (BIO, 0.30, [setup()])}, **kw)
    assert r["rows"] == [] and r["reason"] == r["text"] == reason and calls == []


@pytest.mark.parametrize("market,state,text", [
    ({"state": F.REGIME_CORRECTION}, "correction", "Market in correction: wait. Watch only."),
    ({"state": F.REGIME_UNKNOWN}, "unknown", "Market state not known: watch only."),
    ({"state": "nonsense"}, "unknown", "Market state not known: watch only."),
    (None, "unknown", "Market state not known: watch only."),
    ({"state": F.REGIME_OK}, "not_correction", "Market not in correction. Watch only."),
])
def test_the_market_never_empties_the_list_and_is_always_said(market, state, text):
    row = setup(regime=F.regime_state((market or {}).get("state")))
    r = one(row, market=market)
    assert syms(r) == ["AAA"] and r["rows"][0]["status"] == "ready"
    assert r["market"] == {"state": state, "text": text}


# ── numbers ──────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("key,val", [(k, v) for k in ("pivot", "stop", "last_close")
                                     for v in (float("nan"), float("inf"), None, 0.0)] + [("stop", PIVOT)])
def test_NEGATIVE_a_number_that_is_not_usable_is_never_served(key, val):
    assert one({**setup(), key: val})["dropped"] == {T.D_BAD_NUMBERS: 1}


def test_NEGATIVE_an_infinite_momentum_is_not_known():
    f = frame(0.30)
    f.loc[pd.Timestamp(SESSIONS[-1 - M.skip_sessions()]), "close"] = float("inf")
    assert one(setup(), frames={"AAA": f})["dropped"] == {T.D_NO_MOM: 1}


def test_the_inputs_are_not_changed():
    row = setup(**FAR)
    before = copy.deepcopy(row)
    one(row)
    assert row == before


# ── source guard: watch only ─────────────────────────────────────────────────────────────────────────────────────
def _imported(path):
    out = set()
    for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(n, ast.Import):
            out |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            out |= {n.module} | {f"{n.module}.{a.name}" for a in n.names}
    return out


def test_it_imports_only_the_read_engines():
    assert {m for m in _imported(Path(T.__file__)) if m.split(".")[0] not in ("typing", "datetime", "__future__")} == {
        "sepa", "sepa.deal_status", "sepa.antonacci", "sepa.antonacci.candidates", "sepa.antonacci.channel",
        "sepa.antonacci.holdings", "sepa.antonacci.market", "sepa.antonacci.momentum", "sepa.etf_universe", "sepa.etf_universe.ETF_UNIVERSE", "sepa.short_term",
        "sepa.short_term.build", "sepa.short_term.cross", "supply_demand.sectors",
        "supply_demand.sectors.SECTOR_BY_ID"}


def test_NEGATIVE_no_trading_push_mcp_or_feed_module_names_it():
    """Only this tab's own build and route may read the list, and one offline dry-run script (2026-12-26) that compares
    it with and without the split proof."""
    allowed = {"sepa/antonacci/build.py", "sepa/antonacci/api.py", "scripts/split_proof_compare.py"}
    walked, naming = set(), set()
    for p in BACKEND.rglob("*.py"):
        rel = p.relative_to(BACKEND).as_posix()
        if rel.startswith((".venv/", "tests/")):
            continue
        walked.add(rel)
        if "top_watch" in p.read_text(encoding="utf-8", errors="ignore"):
            naming.add(rel)
    assert {"sepa/antonacci/top_watch.py", "sepa/antonacci/build.py", "main.py"} <= walked       # the walk is real
    assert any(x.startswith("trading/") for x in walked) and any(x.startswith("push/") for x in walked)
    assert naming <= allowed


def test_its_words_hold_no_buy_order():
    src = Path(T.__file__).read_text(encoding="utf-8").lower()
    assert "b" + "ounce" not in src
    assert T.FOOTER == "Research, not tested. Not a buy list."
