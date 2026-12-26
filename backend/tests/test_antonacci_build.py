"""WP-I: Antonacci tab build + api (spec antonacci 2026-12-24 §3, §4, §12; his answers 2026-12-24).

The world: SEPA Short Term's own entry built from the frozen MOD and CART price_cache docs (tests/fixtures/deals/, the
same bars the SST deal regression uses: MOD SST-PP pivot 254.36 / stop 251.34, CART SST-5W pivot 58.34 / stop 55.59),
the frozen ETF bars (tests/fixtures/antonacci/etf_bars_2026_12_24.json: XBI active since 11-30, SMH active, XOP
inactive) and a test industry map whose rows are marked verified. The shipped map is all unverified, so in the app no
industry qualifies yet; that is pinned too. The bill is a test value (the real one is not loaded: HC-3).

THESE NAMES AND VALUES CANNOT CHOOSE A NUMBER. NEGATIVE cases are mandatory (Rule #6): each of the seven gates alone
empties the board; unknown never passes; a deal check never overrides the reviewed deal file.
"""
from __future__ import annotations

import builtins
import copy
import dataclasses
import json
import socket
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from tests import _sst_fixtures as FX
from tests import split_market_fixture as MF
from tests.split_market_fixture import put_market  # noqa: F401
from sepa import deal_status as DS
from sepa import eligibility as E
from sepa.antonacci import build as AB
from sepa.antonacci import candidates as CAND
from sepa.antonacci import channel as C
from sepa.antonacci import constants as K
from sepa.antonacci import market as MK
from sepa.antonacci import momentum as M
from sepa.short_term import bars as B
from sepa.short_term import build as SB
from sepa.short_term import deals as D
from sepa.short_term import filters as F
from short_interest.ssr_lists import SSR_COLL

ET = ZoneInfo("America/New_York")
AS_OF = date(2026, 12, 24)
NOW = datetime(2026, 12, 24, 22, 0, tzinfo=ET)
NAMES = ("MOD", "CART")
DEALS_DIR = FX.FIXTURE_DIR.parent / "deals"
ETF_BARS = json.loads((FX.FIXTURE_DIR.parent / "antonacci" / "etf_bars_2026_12_24.json").read_text())["symbols"]
EMPTY = {"schema": D.SCHEMA, "reviewed_at": "2026-12-24", "records": []}
CLEARED = {"schema": D.SCHEMA, "reviewed_at": "2026-12-24",
           "records": [{"symbol": s, "status": D.NO_DEAL_FOUND, "role": "unknown",
                        "known_from": "2026-12-01T00:00:00Z", "evidence": []} for s in NAMES]}
NO_STORE = {"next": {}, "last": {}, "dilution": {}, "errors": {}}
TEST_BILL = 0.03                     # a test input, not a threshold: SPY's frozen 12-1 is +4.48%


def _row(label, etf, in_paper, holdings="verified"):
    return {"label": label, "etf": etf, "alternative": None, "in_paper": in_paper, "holdings": holdings,
            "note": "test row", "reviewed_at": "2026-12-24" if holdings == "verified" else None}


def _imap(holdings="verified"):
    return {"Biotechnology": _row("Biotechnology", "XBI", True, holdings),
            "Semiconductors": _row("Semiconductors", "SMH", False, holdings),
            "Oil & Gas E&P": _row("Oil & Gas E&P", "XOP", True, holdings)}


def _scan_rows():
    return [{"symbol": "CART", "industry": "Biotechnology", "sector": "Healthcare", "rs_rank": 90,
             "volume": {"up_down_vol_ratio": 1.2, "vol_dryup": 0.7, "is_drying_up": True},
             "fundamentals": {"sales": {"score": 77, "tier": "strong", "growth_yoy_pct": 31.0, "prior_yoy_pct": 24.0,
                                        "accelerating": True, "consecutive_growth_q": 4, "sales_led": True},
                              "earnings_quality": {"score": 64, "tier": "good", "code_33": False,
                                                   "components": {"eps_growth_yoy_pct": 40.0,
                                                                  "eps_prior_yoy_pct": 30.0,
                                                                  "eps_accelerating": True, "npm_expanding": True},
                                                   "red_flags": {"low_quality_beat": False}},
                              "q_eps_growth_pct": 40.0, "rev_q_series": [5, 4, 4, 3, 3]}},
            {"symbol": "MOD", "industry": "Semiconductors", "sector": "Industrials", "rs_rank": 89},
            {"symbol": "TOYS", "industry": "Leisure", "sector": "Consumer"},
            {"symbol": "NOLAB"},
            {"symbol": "XBI", "industry": "Biotechnology", "is_etf": True}]


@pytest.fixture(scope="module")
def stock_metas():
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(FX, "FIXTURE_DIR", DEALS_DIR)
        return {s: FX.meta(s) for s in NAMES}


@pytest.fixture(scope="module")
def etf_metas():
    return {k: B.frame_from_doc(v) for k, v in ETF_BARS.items()}


@pytest.fixture(scope="module")
def entry(stock_metas):
    def scan():
        rows = [{"symbol": s, "rs_rank": 90, "is_etf": False, "is_candidate": False, "last_close": None,
                 "trend": {"passed": 7, "pass_all": False, "checks": {"rs_rank_at_least_70": True}},
                 "stage": {"stage": 2}, "entry_exit": {}} for s in NAMES]
        return {"generated_at": 1798146082, "all_results": rows, "permanent_failures": []}
    return SB.build(scan_fn=scan, load_fn=lambda syms: {s: stock_metas[s] for s in syms if s in stock_metas},
                    deals_doc=EMPTY, as_of=AS_OF, session=AS_OF, etf_list=("SPY", "QQQ", "IWM"),
                    gather_fn=lambda syms: copy.deepcopy(NO_STORE))


def _bill(value=TEST_BILL):
    return lambda w, at: M.BillReturn(w.start, w.end, value, "2026-12-24", "test bill")


def splits_on_file(syms):
    """Fixture updated 2026-12-25 (R2 refix): a good `si_share_basis` splits read (none on file) for every asked name,
    through the one shared reader (`sepa.dual_momentum.read_splits`), so each name's rows carry its per-name record.
    The judge now blocks a name whose rows carry none (a plain `{}` reader = never looked up). 2026-12-25: the proof is
    the synthetic market-wide read, never the stored record."""
    from sepa import dual_momentum as DM
    return DM.read_splits(syms, db={SB.SPLITS_COLL: DM._Served([_split_doc(s) for s in syms]),
                                    SSR_COLL: DM._Served([])}, market=MF.market())


def _split_doc(sym):
    """A stored splits read of the whole judged interval, none on file."""
    return {"_id": sym, "splits": {"status": "ok", "since": "2024-01-02", "rows": [],
                                   "read_at": "2026-12-31T21:00:00Z"}}


def world(entry, stock_metas, etf_metas, **kw):
    """Readers for the good world (one card: CART). Every keyword replaces one input."""
    allm = dict(etf_metas)
    allm.update(kw.pop("stocks", stock_metas))
    calls = kw.pop("calls", None)
    imap = kw.pop("imap", None) or _imap()
    scan = kw.pop("scan", None) or {"all_results": _scan_rows()}
    serve = kw.pop("serve", SB.serve)
    sst_entry = kw.pop("sst_entry", entry)

    def load(syms):
        if calls is not None:
            calls.append(("load", tuple(syms)))
        return {s: allm[s] for s in syms if s in allm}

    base = dict(sst=lambda now: {"state": "ready", "entry": sst_entry, "reason": None}, serve=serve,
                scan=lambda: scan, imap=lambda: imap, load=load, splits=splits_on_file,
                market=lambda: {"state": F.REGIME_OK, "read": True, "reason": None}, bill=_bill(),
                deal_checks=lambda: [], deals_doc=CLEARED)
    base.update(kw)
    return AB.Readers(**base)


def reply(entry, stock_metas, etf_metas, industry_filter=False, **kw):
    return AB.build_reply(now=NOW, readers=world(entry, stock_metas, etf_metas, **kw), industry_filter=industry_filter)


@pytest.fixture()
def W(entry, stock_metas, etf_metas):
    return lambda **kw: reply(entry, stock_metas, etf_metas, **kw)


def served_row(entry, sym, rule, deals_doc=CLEARED, regime=F.REGIME_OK):
    s = SB.serve(entry, regime=regime, switches=AB.all_switches_off(), now=NOW, deals_doc=deals_doc)
    got = [r for sec in s["sections"] for st in F.LISTED for r in sec[st] if r["symbol"] == sym and r["rule"] == rule]
    assert len(got) == 1
    return got[0]


def _syms(r):
    return [c["symbol"] for c in r["cards"]]


def _u(r, sym):
    got = [x for x in r["universe"]["rows"] if x["symbol"] == sym]
    assert len(got) == 1
    return got[0]


# ═══════════════════════════════════════════ the good world ═══════════════════════════════════════════════════════
def test_good_world_serves_one_card_with_sst_pivot_stop_and_state_untouched(W, entry):
    before = copy.deepcopy(entry)
    r = W()
    assert r["state"] == "ready" and _syms(r) == ["CART"] and r["empty_reason"] is None
    c = r["cards"][0]
    sst = served_row(entry, "CART", "SST-5W")
    assert (c["pivot"], c["stop"], c["state"], c["rule"]) == (sst["pivot"], sst["stop"], sst["state"], "SST-5W")
    assert (c["pivot"], c["stop"]) == (pytest.approx(58.34), pytest.approx(55.59))
    assert c["entry"]["stop"] == sst["stop"] and c["entry"]["pivot"] == sst["pivot"]
    assert entry == before, "the SST memo entry is never mutated"
    assert len(c["face"]) == 6 and c["face"][-1].startswith("Why:") and c["why"] == c["face"][-1]
    assert c["face"][4].endswith(DS.TEXT[DS.CLEAR_REVIEWED])
    assert c["etf"] == "XBI" and c["etf_in_trend_since"] == "2026-11-30" and c["frame"] == "weekly"
    assert c["mom_12_1"] == pytest.approx(0.27359538, abs=1e-6) and c["spy_12_1"] == pytest.approx(0.04479912,
                                                                                                    abs=1e-6)
    assert r["header"] == "Research. Unmeasured. No proven edge." and "not Antonacci's ETF strategy" in r["subtitle"]
    assert r["reads"]["spy_vs_bill"]["state"] == MK.RISK_ON and r["reads"]["house_market"]["state"] == F.REGIME_OK
    assert r["basis"] == "price" and "dividends not counted" in r["basis_text"]
    json.dumps(AB and __import__("sepa.short_term.api", fromlist=["clean"]).clean(r), allow_nan=False)


def test_sst_is_served_with_every_switch_off_and_the_house_market_state(entry, stock_metas, etf_metas):
    seen = []

    def spy(e, **k):
        seen.append(k)
        return SB.serve(e, **k)
    for st in (F.REGIME_OK, F.REGIME_CORRECTION, F.REGIME_UNKNOWN):
        reply(entry, stock_metas, etf_metas, serve=spy, market=lambda st=st: {"state": st, "reason": None})
        assert seen[-1]["switches"] == {k: False for k in F.SWITCHES} and seen[-1]["regime"] == st


def test_the_shipped_map_qualifies_no_industry_and_the_shipped_deal_file_is_empty(W):
    # refix 2026-12-25: the shipped map is all unverified while two of its ETFs are in trend in the frozen bars
    # (XBI, MLPX), so the reason says THAT ("2 in trend, holdings not verified"), never the false "no industry in
    # trend"; they are named (12-month vs SPY order) and their charts are served
    r = W(imap=C.load_industry_map())
    assert r["cards"] == [] and r["industries"] == []
    assert r["empty_reason"]["code"] == "in_trend_holdings_unverified"
    assert r["empty_reason"]["text"] == f"2 {CAND.UNVERIFIED_IN_TREND}" == "2 in trend, holdings not verified"
    assert [x["etf"] for x in r["industries_unverified_in_trend"]] == ["XBI", "MLPX"]
    assert all(x["state"]["state"] == C.ACTIVE for x in r["industries_unverified_in_trend"])
    assert r["industries_unverified_in_trend_n"] == 2 and set(r["charts"]) == {"XBI", "MLPX"}
    assert CAND.load_deal_checks() == []


def test_default_bill_reader_is_not_loaded_so_no_card(W):
    assert AB.default_readers().bill is AB._no_bill, "same as DM v2: bill=None until he turns the rows on"
    r = W(bill=AB._no_bill)
    assert r["cards"] == [] and r["bill"]["loaded"] is False
    assert r["empty_reason"]["code"] == "bill_not_loaded" and r["empty_reason"]["text"] == MK.BILL_NOT_LOADED_TEXT
    assert r["reads"]["spy_vs_bill"]["state"] == MK.UNKNOWN
    assert _u(r, "CART")["gates"]["momentum"]["pass"] is False


# ═════════════════════════════════════ each of the seven gates alone empties the board ════════════════════════════
def _bump_start(meta, factor):
    """CART with the close on the 12-1 window's first day raised: only its 12-1 falls (SST reads its own entry)."""
    m = copy.deepcopy(meta)
    df = m["frame"]
    days = B._days(df)
    sessions = B.market_days(date(2025, 1, 1), AS_OF)
    i = days.index(sessions[-M.bars_needed()])
    df.iloc[i, df.columns.get_loc("close")] *= factor
    return m


def _thin(meta):
    m = copy.deepcopy(meta)
    m["frame"]["volume"] = m["frame"]["volume"] * 0.01
    return m


def _without(entry, sym):
    e = dict(entry)
    e["rows"] = [r for r in entry["rows"] if r["symbol"] != sym]
    return e


GATE_CASES = {
    "1_industry": (dict(imap=_imap("unverified")), "industry", "in_trend_holdings_unverified"),
    "2_momentum": ("bump", "momentum", "no_momentum"),
    "3_eligibility": ("thin", "eligibility", "none_eligible"),
    "4_structure": ("no_sst_row", "structure", "no_structure"),
    "5_house_market": (dict(market=lambda: {"state": F.REGIME_CORRECTION, "reason": MK.CORRECTION_TEXT}),
                       "house_market", "market_correction"),
    "6_spy_vs_bill": (dict(spy_bill=lambda s, b: {"state": MK.DEFENSIVE, "text": "SPY below the bill",
                                                    "reason": "SPY below the bill"}),
                      "spy_vs_bill", "spy_below_bill"),
    "7_deal_check": (dict(deals_doc=EMPTY), "deal_check", "needs_deal_check"),
}


@pytest.mark.parametrize("case", sorted(GATE_CASES))
def test_NEGATIVE_each_gate_alone_empties_the_board(case, entry, stock_metas, etf_metas):
    how, gate, code = GATE_CASES[case]
    if how == "bump":
        kw = dict(stocks={**stock_metas, "CART": _bump_start(stock_metas["CART"], 1.30)})
    elif how == "thin":
        kw = dict(stocks={**stock_metas, "CART": _thin(stock_metas["CART"])})
    elif how == "no_sst_row":
        kw = dict(sst_entry=_without(entry, "CART"))
    else:
        kw = how
    r = reply(entry, stock_metas, etf_metas, **kw)
    assert r["state"] == "ready" and r["cards"] == [], case
    u = _u(r, "CART")
    failing = [g for g, v in u["gates"].items() if not v["pass"] and v["reason"] != CAND.NOT_READ]
    assert failing == [gate] and u["first_fail"] == gate, (case, failing, u["gates"])
    assert r["empty_reason"]["code"] == code and r["empty_reason"]["headline"] == "No qualified setup."


def test_NEGATIVE_above_the_bill_but_not_above_spy_is_no_card(entry, stock_metas, etf_metas):
    r = reply(entry, stock_metas, etf_metas, bill=_bill(0.0),
              stocks={**stock_metas, "CART": _bump_start(stock_metas["CART"], 1.249)})
    u = _u(r, "CART")
    assert r["cards"] == [] and r["reads"]["spy_vs_bill"]["state"] == MK.RISK_ON
    assert 0.0 < u["mom_12_1"] < r["spy"]["mom_12_1"] and u["vs_bill"] == M.PASS and u["vs_spy"] == M.FAIL
    assert u["gates"]["momentum"] == {"pass": False, "reason": "12-1 not above SPY"}


def test_NEGATIVE_above_spy_but_not_above_the_bill_is_no_card(W):
    r = W(bill=_bill(0.30))
    u = _u(r, "CART")
    assert r["cards"] == [] and u["vs_spy"] == M.PASS and u["vs_bill"] == M.UNKNOWN
    assert u["gates"]["momentum"]["pass"] is False and "dividends not counted" in u["gates"]["momentum"]["reason"]


def test_a_name_the_default_sst_page_would_hide_says_so(parts):
    hv, served, sb = parts
    sv = copy.deepcopy(served)
    for sec in sv["sections"]:
        for st in F.LISTED:
            for r in sec[st]:
                if r["symbol"] == "CART":
                    r["rs"] = 64
    b = _assemble(hv["view"], sv, sb)
    assert [c["symbol"] for c in b["cards"]] == ["CART"], "RS is shown here, never a gate"
    assert b["cards"][0]["hidden_on_sst"] == "hidden on SEPA Short Term: RS 64"
    assert _assemble(hv["view"], served, sb)["cards"][0]["hidden_on_sst"] is None


def test_NEGATIVE_sections_4_and_5_never_give_a_card(parts):
    hv, served, sb = parts
    for target in ("4", "5"):
        sv = copy.deepcopy(served)
        moved = []
        for sec in sv["sections"]:
            for st in F.LISTED:
                moved += [r for r in sec[st] if r["symbol"] == "CART"]
                sec[st] = [r for r in sec[st] if r["symbol"] != "CART"]
        dest = next(sc for sc in sv["sections"] if sc["section"] == target)
        for r in moved:
            dest[r["state"]].append(r)
        b = _assemble(hv["view"], sv, sb)
        assert b["cards"] == [] and b["empty_reason"]["code"] == "no_structure", target


def test_NEGATIVE_no_sst_row_with_a_pending_deal_names_the_deal(entry, stock_metas, etf_metas):
    r = reply(entry, stock_metas, etf_metas, sst_entry=_without(entry, "CART"), deals_doc=None)
    g = _u(r, "CART")["gates"]
    assert g["structure"]["pass"] is False and g["deal_check"] == {"pass": False, "reason": DS.TEXT[DS.PENDING_TARGET]}
    r = reply(entry, stock_metas, etf_metas, sst_entry=_without(entry, "CART"), deals_doc=EMPTY)
    assert _u(r, "CART")["gates"]["deal_check"] == {"pass": False, "reason": DS.TEXT[DS.NOT_CHECKED]}


def test_NEGATIVE_market_correction_puts_the_name_in_the_market_fold_naming_the_read(W):
    r = W(market=lambda: {"state": F.REGIME_CORRECTION, "reason": MK.CORRECTION_TEXT})
    fold = r["folds"]["blocked_by_market"]
    assert [x["symbol"] for x in fold] == ["CART"] and fold[0]["blocked_by"] == [MK.CORRECTION_TEXT]
    assert r["empty_reason"]["text"] == "house market in correction: 1 would be Ready without it"
    assert r["folds"]["needs_deal_check"] == []


def test_NEGATIVE_unknown_market_state_is_no_cards_though_sst_leaves_it_uncapped(W, entry):
    assert served_row(entry, "CART", "SST-5W", regime=F.REGIME_UNKNOWN)["state"] == F.READY
    r = W(market=lambda: {"state": F.REGIME_UNKNOWN, "reason": MK.NOT_READ})
    assert r["cards"] == [] and r["empty_reason"] == {**r["empty_reason"], "code": "market_unknown",
                                                      "text": MK.NOT_READ}
    assert r["folds"]["blocked_by_market"][0]["blocked_by"] == [MK.NOT_READ]


def test_NEGATIVE_spy_vs_bill_unknown_is_no_cards(W):
    r = W(spy_bill=lambda s, b: {"state": MK.UNKNOWN, "text": "SPY vs bill not known", "reason": None})
    assert r["cards"] == [] and r["empty_reason"]["code"] == "spy_bill_unknown"
    assert r["folds"]["blocked_by_market"][0]["blocked_by"] == ["SPY vs bill not known"]


def test_both_market_reads_failing_are_both_named(W):
    r = W(market=lambda: {"state": F.REGIME_CORRECTION, "reason": MK.CORRECTION_TEXT},
          spy_bill=lambda s, b: {"state": MK.DEFENSIVE, "text": "SPY below the bill", "reason": "SPY below the bill"})
    assert r["folds"]["blocked_by_market"][0]["blocked_by"] == [MK.CORRECTION_TEXT, "SPY below the bill"]


# ═════════════════════════════════════════════════ deal checks ════════════════════════════════════════════════════
def _rec(sym, at, **kw):
    r = {"symbol": sym, "result": "no_deal_found", "checked_at": at, "source": "EDGAR full-text search",
         "reviewer": "test"}
    r.update(kw)
    return r


def _checks(*recs):
    return CAND.validate_deal_checks({"schema": CAND.DEAL_CHECKS_SCHEMA, "records": list(recs)})


def test_unchecked_name_waits_in_the_deal_fold_never_a_card(W, entry):
    r = W(deals_doc=EMPTY)
    assert r["cards"] == [] and [x["symbol"] for x in r["folds"]["needs_deal_check"]] == ["CART"]
    assert r["folds"]["needs_deal_check"][0]["deal"]["text"] == DS.TEXT[DS.NOT_CHECKED]
    assert _u(r, "CART")["eligibility"]["status"] == E.NEEDS_DEAL_CHECK
    sst = served_row(entry, "CART", "SST-5W", deals_doc=EMPTY)
    assert sst["state"] == F.WATCH and sst["needs_deal_check"] is True


def test_a_dated_deal_check_after_the_pivot_clears_the_card_with_sst_levels(W, entry):
    sst = served_row(entry, "CART", "SST-5W", deals_doc=EMPTY)
    pivot_day = sst["facts"]["pivot_set_on"]
    assert pivot_day is not None
    r = W(deals_doc=EMPTY, deal_checks=lambda: _checks(_rec("CART", "2026-12-24T12:00:00-05:00")))
    assert _syms(r) == ["CART"]
    c = r["cards"][0]
    assert (c["pivot"], c["stop"], c["state"]) == (sst["pivot"], sst["stop"], F.READY)
    assert c["deal"]["ok"] is True and c["deal"]["text"] == "no deal found as of 12-24"
    assert c["deal"]["source"] == "antonacci deal_checks.json"
    assert "no deal found as of 12-24" in c["face"][4]


def test_NEGATIVE_a_deal_check_older_than_the_pivot_does_not_count(W, entry):
    pivot_day = date.fromisoformat(served_row(entry, "CART", "SST-5W", deals_doc=EMPTY)["facts"]["pivot_set_on"])
    old = datetime.combine(pivot_day - timedelta(days=1), datetime.min.time(), tzinfo=ET).isoformat()
    r = W(deals_doc=EMPTY, deal_checks=lambda: _checks(_rec("CART", old)))
    assert r["cards"] == [] and [x["symbol"] for x in r["folds"]["needs_deal_check"]] == ["CART"]
    assert "older than the pivot" in _u(r, "CART")["gates"]["deal_check"]["reason"]


def test_NEGATIVE_a_deal_check_after_the_as_of_moment_is_invisible(W):
    r = W(deals_doc=EMPTY, deal_checks=lambda: _checks(_rec("CART", "2026-12-25T09:00:00-05:00")))
    assert r["cards"] == [] and _u(r, "CART")["gates"]["deal_check"]["reason"] == DS.TEXT[DS.NOT_CHECKED]


def test_NEGATIVE_another_symbols_check_does_not_clear(W):
    r = W(deals_doc=EMPTY, deal_checks=lambda: _checks(_rec("MOD", "2026-12-24T12:00:00-05:00")))
    assert "CART" not in _syms(r)


def test_NEGATIVE_a_deal_check_never_overrides_the_reviewed_file(W):
    """CART is the target of DoorDash's cash-and-stock deal in the real reviewed file (accepted 2026-10-29)."""
    r = W(deals_doc=None, deal_checks=lambda: _checks(_rec("CART", "2026-12-24T12:00:00-05:00")))
    u = _u(r, "CART")
    assert r["cards"] == [] and u["eligibility"]["status"] == E.BLOCKED and "deal" in u["eligibility"]["reasons"]
    assert r["folds"]["needs_deal_check"] == [] and u["outcome"] == CAND.OUT_BLOCKED


def test_mod_regression_blocked_by_the_reviewed_deal_on_the_tab(W):
    r = W(deals_doc=None)
    u = _u(r, "MOD")
    assert u["eligibility"]["status"] == E.BLOCKED and "deal" in u["eligibility"]["reasons"]
    assert "MOD" not in _syms(r) and "MOD" not in [x["symbol"] for x in r["folds"]["needs_deal_check"]]


def test_NEGATIVE_pivot_date_unknown_means_the_check_cannot_count():
    recs = _checks(_rec("ABC", "2026-12-24T12:00:00-05:00"))
    assert CAND.deal_check_for("ABC", NOW, None, recs)["ok"] is False
    assert CAND.deal_check_for("ABC", NOW, None, recs)["reason"] == CAND.NO_PIVOT_DATE
    assert CAND.deal_check_for("ABC", NOW, "2026-12-24", recs)["ok"] is True
    assert CAND.deal_check_for("ABC", NOW, "2026-12-25", recs)["ok"] is False


@pytest.mark.parametrize("bad", [
    {"schema": "x", "records": []},
    {"schema": CAND.DEAL_CHECKS_SCHEMA, "records": {}},
    {"schema": CAND.DEAL_CHECKS_SCHEMA, "records": [{"symbol": "A", "result": "no_deal_found",
                                                     "checked_at": "2026-12-24T12:00:00Z", "source": "s"}]},
    {"schema": CAND.DEAL_CHECKS_SCHEMA, "records": [_rec("A", "2026-12-24T12:00:00Z", status="clear")]},
    {"schema": CAND.DEAL_CHECKS_SCHEMA, "records": [_rec("A", "2026-12-24T12:00:00Z", result="clear")]},
    {"schema": CAND.DEAL_CHECKS_SCHEMA, "records": [_rec("A", "2026-12-24T12:00:00")]},
    {"schema": CAND.DEAL_CHECKS_SCHEMA, "records": [_rec("A", "2026-12-24T12:00:00Z", reviewer=" ")]},
    {"schema": CAND.DEAL_CHECKS_SCHEMA, "records": [_rec("", "2026-12-24T12:00:00Z")]},
    {"schema": CAND.DEAL_CHECKS_SCHEMA, "records": [_rec("A", "2026-12-24T12:00:00Z"),
                                                    _rec("a", "2026-12-24T07:00:00-05:00")]},
])
def test_NEGATIVE_a_malformed_deal_check_file_is_refused(bad):
    with pytest.raises(ValueError):
        CAND.validate_deal_checks(bad)


def test_NEGATIVE_a_refused_deal_check_file_is_an_error_state_not_an_empty_board(W):
    def bad():
        raise ValueError("deal checks: schema must be ...")
    r = W(deal_checks=bad)
    assert r["state"] == "error" and "deal_checks.json refused" in r["reason"] and "cards" not in r


# ═══════════════════════════════════════════════ the board's shape ════════════════════════════════════════════════
def _clone_world(W_reply_view, served, n, *, sectors=None, buy_ready=()):
    """n copies of CART (A0..An-1) in the view and the served SST reply."""
    view = copy.deepcopy(W_reply_view)
    cart = view["names"].pop("CART")
    view["names"].pop("MOD", None)
    sv = copy.deepcopy(served)
    base = [r for sec in sv["sections"] for st in F.LISTED for r in sec[st] if r["symbol"] == "CART"]
    for sec in sv["sections"]:
        for st in F.LISTED:
            sec[st] = [r for r in sec[st] if r["symbol"] != "CART"]
    for i in range(n):
        s = f"A{i}"
        x = copy.deepcopy(cart)
        x["symbol"] = s
        x["read"] = dataclasses.replace(cart["read"], symbol=s)
        x["sector"] = (sectors or ["Healthcare"] * n)[i]
        view["names"][s] = x
        for r0 in base:
            r = copy.deepcopy(r0)
            r["symbol"] = s
            if s in buy_ready:
                r["state_uncapped"] = F.BUY_READY
            sec = next(sc for sc in sv["sections"] if sc["section"] == "1")
            sec[r["state"]].append(r)
    return view, sv


@pytest.fixture()
def parts(entry, stock_metas, etf_metas):
    rd = world(entry, stock_metas, etf_metas)
    hv = AB.heavy(session=AS_OF, at=NOW, rd=rd)
    served = SB.serve(entry, regime=F.REGIME_OK, switches=AB.all_switches_off(), now=NOW, deals_doc=CLEARED)
    sb = MK.spy_vs_bill(hv["spy_series"], hv["bill"])
    return hv, served, sb


def _assemble(view, served, sb, **kw):
    return CAND.assemble(view, served, sst_state="ready", sst_reason=None,
                         market=kw.pop("market", {"state": F.REGIME_OK}), spy_bill=sb, deal_checks=[], at=NOW, **kw)


def test_at_most_five_unique_cards_ordered_buy_ready_first_never_padded(parts):
    hv, served, sb = parts
    view, sv = _clone_world(hv["view"], served, 7, buy_ready=("A6",))
    b = _assemble(view, sv, sb)
    assert [c["symbol"] for c in b["cards"]] == ["A6", "A0", "A1", "A2", "A3"]
    assert b["qualified_n"] == 7 and b["not_shown_over_max"] == 2 and CAND.MAX_CARDS == 5
    view2, sv2 = _clone_world(hv["view"], served, 2)
    b2 = _assemble(view2, sv2, sb)
    assert [c["symbol"] for c in b2["cards"]] == ["A0", "A1"] and b2["not_shown_over_max"] == 0


def test_a_second_setup_of_the_same_ticker_is_one_card(parts):
    hv, served, sb = parts
    sv = copy.deepcopy(served)
    cart = next(r for sec in sv["sections"] for st in F.LISTED for r in sec[st] if r["symbol"] == "CART")
    twin = copy.deepcopy(cart)
    twin["rule"] = "SST-MO"
    next(sc for sc in sv["sections"] if sc["section"] == "1")[twin["state"]].append(twin)
    b = _assemble(hv["view"], sv, sb)
    assert [c["symbol"] for c in b["cards"]] == ["CART"]


def test_concentration_line_and_all_one_sector_warning_without_a_cap(parts):
    hv, served, sb = parts
    view, sv = _clone_world(hv["view"], served, 3)
    b = _assemble(view, sv, sb)
    assert len(b["cards"]) == 3 and b["concentration"]["all_one_sector"] is True
    assert b["concentration"]["lines"] == ["3 of 3 are Healthcare"] and b["concentration"]["warning"]
    view, sv = _clone_world(hv["view"], served, 3, sectors=["Healthcare", "Healthcare", "Energy"])
    b = _assemble(view, sv, sb)
    assert len(b["cards"]) == 3 and b["concentration"]["all_one_sector"] is False
    assert b["concentration"]["lines"] == ["2 of 3 are Healthcare"] and b["concentration"]["warning"] is None


def test_industry_comparison_is_shown_and_gates_only_when_its_filter_is_on(parts):
    hv, served, sb = parts
    view = copy.deepcopy(hv["view"])
    view["names"]["CART"]["read"] = dataclasses.replace(view["names"]["CART"]["read"], industry_diff=-0.01)
    off = _assemble(view, served, sb)
    assert [c["symbol"] for c in off["cards"]] == ["CART"] and off["cards"][0]["industry_diff"] == -0.01
    on = _assemble(view, served, sb, industry_filter=True)
    assert on["cards"] == [] and on["empty_reason"]["code"] == "no_momentum"
    assert "industry filter on" in on["empty_reason"]["text"]
    view["names"]["CART"]["read"] = dataclasses.replace(view["names"]["CART"]["read"], industry_diff=None)
    assert _assemble(view, served, sb, industry_filter=True)["cards"] == [], "unknown never passes"


def test_NEGATIVE_no_volume_gate_volume_changes_nothing(W):
    a = W()
    rows = _scan_rows()
    rows[0]["volume"] = {"up_down_vol_ratio": 0.1, "vol_dryup": 9.9, "is_drying_up": False}
    b = W(scan={"all_results": rows})
    assert _syms(a) == _syms(b) == ["CART"]
    assert b["cards"][0]["drawer"]["volume"] == {"scan": rows[0]["volume"], "gate": "recorded, not a gate"}


def test_stockbee_fields_raw_and_scores_labelled_house_data(W):
    sb = W()["cards"][0]["drawer"]["stockbee"]
    assert sb["loaded"] and sb["sales"]["tier"] == "strong" and sb["sales"]["growth_yoy_pct"] == 31.0
    assert sb["acceleration"]["accelerating"] is True and sb["acceleration"]["prior_yoy_pct"] == 24.0
    assert sb["earnings_quality"]["eps_growth_yoy_pct"] == 40.0 and sb["history"]["rev_q_series"] == [5, 4, 4, 3, 3]
    assert sb["house_scores"] == {"label": "house data, not Bonde's", "sales_score": 77,
                                  "earnings_quality_score": 64}
    assert "score" not in sb["sales"]
    rows = _scan_rows()
    rows[0].pop("fundamentals")
    sb2 = W(scan={"all_results": rows})["cards"][0]["drawer"]["stockbee"]
    assert sb2["loaded"] is False and sb2["house_scores"] is None


def test_precision_entry_reuses_sst_and_never_offers_a_tighter_stop(W, entry):
    c = W()["cards"][0]
    sst = served_row(entry, "CART", "SST-5W")
    e = c["entry"]
    assert e["stop"] == sst["stop"] == c["stop"] and e["pivot"] == sst["pivot"] and e["max_buy"] == sst["max_buy"]
    assert "shadow only" in e["timing"] and e["volume_at_trigger"] == "recorded, not a gate"
    assert e["size"] == "no budget set" and "no result claimed" in e["result"]
    stops = {k for k in c if "stop" in k}
    assert stops == {"stop", "sst_stop_pct"}


def test_leading_industries_rows_ordered_by_12_month_vs_spy_and_counted(W):
    r = W()
    assert [i["etf"] for i in r["industries"]] == ["XBI", "SMH"] and r["industries_qualifying_n"] == 2
    assert r["industries"][0]["vs_spy"] > r["industries"][1]["vs_spy"]
    x = r["industries"][0]
    assert x["state"]["entry_date"] == "2026-11-30" and x["dollar_vol"] > 0 and x["vol_14"] is not None
    assert x["rotation"] is None and "not joined" in x["rotation_reason"]
    allr = {i["etf"]: i for i in r["universe"]["industries_all"]}
    assert allr["XOP"]["qualified"] is False and allr["XOP"]["state"] == C.INACTIVE
    assert r["universe"]["no_etf_industries"] == [{"label": "Leisure", "n": 1}]
    assert r["universe"]["no_label_n"] == 1
    assert "XBI" not in [u["symbol"] for u in r["universe"]["rows"]], "an ETF row is not a stock"


def test_at_most_five_leading_industries(parts):
    hv, served, sb = parts
    view = copy.deepcopy(hv["view"])
    base = view["industries"][0]
    view["industries"] = [dict(base, etf=f"E{i}", vs_spy=i / 100, qualified=True) for i in range(7)]
    b = _assemble(view, served, sb)
    assert [i["etf"] for i in b["industries"]] == ["E6", "E5", "E4", "E3", "E2"] and b["industries_qualifying_n"] == 7


# ════════════════════════════════════════════════════ charts ══════════════════════════════════════════════════════
BAR_KEYS = {"d", "o", "h", "l", "c", "v", "ema20", "keltner_up", "keltner_lo", "donchian_up", "donchian_dn40",
            "stop", "in_trend"}


def test_etf_chart_carries_only_the_rules_lines_and_matches_the_engine(W, etf_metas):
    r = W()
    ch = r["charts"]["XBI"]
    assert ch["role"] == "etf" and len(ch["bars"]) == M.lookback_sessions() and ch["closed_only"] is True
    assert all(set(b) == BAR_KEYS for b in ch["bars"]), "no 50/150/200 or 9/21 lines: only this rule's lines"
    st = C.live_state("XBI", B.closed(etf_metas["XBI"])["closed"],
                      sessions=B.market_days(date(2025, 1, 1), AS_OF))
    assert ch["header"]["first_confirmed"] == st["entry_date"] == "2026-11-30"
    assert ch["header"]["stop"] == st["stop_next_session"] and ch["header"]["status"] == C.ACTIVE
    for b in ch["bars"]:
        if b["ema20"] is not None and b["keltner_up"] is not None:
            assert b["keltner_lo"] == pytest.approx(2 * b["ema20"] - b["keltner_up"], abs=1e-3)
            assert b["keltner_lo"] <= b["ema20"] <= b["keltner_up"]
        if not b["in_trend"]:
            pass
    stops = [b for b in ch["bars"] if b["stop"] is not None]
    assert stops and all(b2["stop"] >= b1["stop"] - 1e-9 for b1, b2 in zip(stops, stops[1:])
                         if b1["in_trend"] and b2["in_trend"]), "the stop never falls inside one trend"
    first_in = next(i for i, b in enumerate(ch["bars"]) if b["d"] == "2026-11-30")
    assert ch["bars"][first_in]["stop"] is None, "no stop on the entry bar (first stop from the next session)"
    assert any(m["kind"] == "entry" and m["date"] == "2026-11-30" for m in ch["markers"])
    assert "display only" in ch["legend"]["keltner_lo"] and "NOT the stop" in ch["legend"]["keltner_lo"]


STOCK_BAR_KEYS = (BAR_KEYS - {"stop"}) | {"channel_stop"}


def test_stock_chart_draws_the_channel_stop_and_exits_as_display_only_beside_the_sst_stop(W, entry, stock_metas):
    """Refix 2026-12-25 (his 12-25 list: markers and the stop; "industry rows and stock cards both get them"). The
    channel's stop and exits are served under their own key and words; the card's stop stays SST's structural one."""
    r = W()
    ch = r["charts"]["CART"]
    sst = served_row(entry, "CART", "SST-5W")
    assert ch["role"] == "stock" and all(set(b) == STOCK_BAR_KEYS for b in ch["bars"])
    assert "stop" not in ch["lines"] and "channel_stop" in ch["lines"]
    # the same engine run as an ETF chart of the same frame: the channel stop IS the engine's stop, bar for bar
    frame = B.closed(stock_metas["CART"])["closed"]
    sessions = B.market_days(date(2025, 1, 1), AS_OF)
    as_etf = AB.chart("CART", frame, sessions, role="etf")
    assert [b["channel_stop"] for b in ch["bars"]] == [b["stop"] for b in as_etf["bars"]]
    assert any(b["channel_stop"] is not None for b in ch["bars"]), "CART's channel had trends in 12 months"
    exits = [m for m in ch["markers"] if m["kind"] == C.EXIT]
    assert exits and [m["date"] for m in exits] == [m["date"] for m in as_etf["markers"] if m["kind"] == C.EXIT]
    assert all(m["display"] == AB.CHANNEL_DISPLAY_ONLY == "channel, display only" for m in exits)
    assert not [m for m in ch["markers"] if m["kind"] == C.ENTRY and "display" in m]
    # the trade stop is SST's and only SST's
    assert ch["header"]["stop"] == sst["stop"] and ch["levels"]["stop"] == sst["stop"]
    assert ch["header"]["channel_stop_role"] == "channel, display only"
    assert ch["levels"]["pivot"] == sst["pivot"] and ch["header"]["status"] == F.READY
    assert "display only" in ch["header"]["channel_role"]
    assert "display only" in ch["legend"]["channel_stop"] and "NOT the trade stop" in ch["legend"]["channel_stop"]
    assert "channel, display only" in ch["legend"]["markers"] and "trade stop" in ch["legend"]["sst_stop"]
    assert "stop" not in ch["legend"]
    assert set(r["charts"]) == {"XBI", "SMH", "CART"}


def test_NEGATIVE_etf_chart_keeps_its_own_stop_and_unlabelled_exits(W):
    ch = W()["charts"]["XBI"]
    assert "stop" in ch["lines"] and "channel_stop" not in ch["lines"]
    assert all("channel_stop" not in b for b in ch["bars"]) and "channel_stop" not in ch["header"]
    assert all("display" not in m for m in ch["markers"])


# ═════════════════════════════════════════ reads, errors, no side effects ═════════════════════════════════════════
def test_stocks_of_non_qualifying_industries_are_listed_but_not_read(entry, stock_metas, etf_metas):
    calls = []
    imap = _imap()
    imap["Semiconductors"] = _row("Semiconductors", "SMH", False, "unverified")
    r = reply(entry, stock_metas, etf_metas, calls=calls, imap=imap)
    loaded = {s for _, syms in calls for s in syms}
    assert "MOD" not in loaded and "CART" in loaded
    u = _u(r, "MOD")
    assert u["first_fail"] == "industry" and u["reason"] == "fund holdings not verified" and u["mom_12_1"] is None


def test_NEGATIVE_sst_warming_and_failed_are_named_reasons(W):
    r = W(sst=lambda now: {"state": "warming", "entry": None, "reason": None})
    assert r["state"] == "ready" and r["cards"] == [] and r["empty_reason"]["code"] == "still_building"
    r = W(sst=lambda now: {"state": "error", "entry": None, "reason": "the price store is not reachable"})
    assert r["cards"] == [] and r["empty_reason"]["code"] == "sst_failed" and "not reachable" in \
        r["empty_reason"]["text"]

    def boom(e, **k):
        raise RuntimeError("serve broke")
    r = W(serve=boom)
    assert r["cards"] == [] and r["empty_reason"]["code"] == "sst_failed" and r["sst"]["state"] == "error"


def test_NEGATIVE_an_unreadable_price_store_or_missing_scan_is_an_error_not_an_empty_list(W):
    def down(syms):
        raise B.BarsUnavailable(B.STORE_UNAVAILABLE)
    r = W(load=down)
    assert r["state"] == "error" and "price store" in r["reason"] and "cards" not in r
    r = W(scan=lambda: None)
    assert r["state"] == "error" and "no SEPA scan" in r["reason"]


def test_NEGATIVE_a_bill_on_another_window_is_refused(W):
    r = W(bill=lambda w, at: M.BillReturn(w.start - timedelta(days=1), w.end, 0.01, "x", "x"))
    assert r["cards"] == [] and r["bill"]["loaded"] is False and "differs" in r["bill"]["reason"]


class _BillDB:
    def __init__(self, rows):
        self.rows = rows

    def __getitem__(self, name):
        assert name == "antonacci_inputs"
        outer = self

        class Coll:
            def find(self, q, *a, **k):
                return [r for r in outer.rows if r["kind"] in q["kind"]["$in"] and r["series"] == q["series"]]

            def __getattr__(self, n):
                raise AssertionError(f"collection.{n} called")
        return Coll()


BILL_READ_AT = "2026-12-24T16:30:00-05:00"      # before NOW. It was 12-31, a week after the moment judged (2026-12-26)


def _bill_rows(start, end, pct):
    from sepa import bills as BL
    d, obs = start, []
    while d <= end:
        obs.append((d.isoformat(), pct))
        d += timedelta(days=1)
    return BL.rows_from_parsed({"kind": BL.QUOTE, "series": "DGS1MO", "observations": obs, "source": "test"},
                               BILL_READ_AT)


def test_default_bill_reader_reads_wp_b_stored_rows_over_the_exact_window(W):
    w = M.Window(date(2025, 12, 23), date(2026, 11, 24), date(2026, 12, 24))
    assert AB.stored_bill(lambda: None)(w, NOW).value is None, "no handle = not loaded"
    assert AB.stored_bill(lambda: _BillDB([]))(w, NOW).value is None, "no rows = not loaded, never zero"
    br = AB.stored_bill(lambda: _BillDB(_bill_rows(date(2025, 12, 1), date(2026, 12, 24), 3.65)))(w, NOW)
    assert (br.start, br.end) == (w.start, w.end) and br.value == pytest.approx((1 + 0.0365 / 365) ** 336 - 1)
    stale = AB.stored_bill(lambda: _BillDB(_bill_rows(date(2025, 12, 1), date(2026, 6, 1), 3.65)))(w, NOW)
    assert stale.value is None, "a read that stops before the window end is not known"
    r = W(bill=AB.stored_bill(lambda: _BillDB(_bill_rows(date(2025, 12, 1), date(2026, 12, 24), 3.65))))
    assert _syms(r) == ["CART"] and r["bill"]["loaded"] is True
    assert (r["bill"]["reason_code"], r["bill"]["missing_date"], r["bill"]["label"]) == (None, None, PROXY)

    def down(w, at):
        raise RuntimeError("store down")
    r = W(bill=down)
    assert r["cards"] == [] and r["bill"]["loaded"] is False and "not read" in r["bill"]["reason"]


PROXY = "operational proxy: 1-month Treasury yield accrued, not an observed bill total return"


def _texts(x):
    if isinstance(x, dict):
        for v in x.values():
            yield from _texts(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from _texts(v)
    elif isinstance(x, str):
        yield x


@pytest.mark.parametrize("read_at,drop,code,day,text", [
    ("2026-12-24T16:30:00-05:00", date(2026, 3, 10), "bill_expected_rate_missing", "2026-03-10",
     "an expected Treasury-bill rate is missing: 2026-03-10"),
    ("2026-12-24T22:00:01-05:00", None, "bill_read_after_moment_judged", None,
     "the Treasury-bill read was made after the moment judged"),
    ("2026-11-24T16:00:00-05:00", None, "bill_read_before_window_end", "2026-11-23",
     "Treasury-bill rate not read up to the window end: 2026-11-23"),
])
def test_NEGATIVE_a_bill_that_is_loaded_but_blocked_says_why_everywhere_never_not_loaded(W, read_at, drop, code, day,
                                                                                       text):
    """The board is judged at NOW (12-24 22:00 ET). The words change; every gate stays where "not loaded" put it."""
    from sepa import bills as BL
    d, obs = date(2025, 12, 1), []
    while d.isoformat() <= min("2026-12-22", read_at[:10]):
        if d.weekday() < 5 and d not in BL.BOND_CLOSED and d != drop:
            obs.append((d.isoformat(), 3.65))
        d += timedelta(days=1)
    rows = BL.rows_from_parsed({"kind": BL.QUOTE, "series": "DGS1MO", "observations": obs, "source": "test",
                                "no_rate_days": [x.isoformat() for x in sorted(BL.BOND_CLOSED)
                                                 if "2025-12-01" <= x.isoformat() <= obs[-1][0]]}, read_at)
    r, none = W(bill=AB.stored_bill(lambda: _BillDB(rows))), W(bill=AB._no_bill)
    b = r["bill"]
    assert b["loaded"] is False and b["value"] is None and b["source"] == "DGS1MO"
    assert (b["reason"], b["reason_code"], b["missing_date"], b["label"]) == (text, code, day, PROXY)
    assert r["empty_reason"]["code"] == "bill_not_loaded" and r["empty_reason"]["text"] == text
    assert r["reads"]["spy_vs_bill"]["state"] == MK.UNKNOWN and r["reads"]["spy_vs_bill"]["reason"] == text
    assert _u(r, "CART")["gates"]["momentum"]["reason"] == _u(r, "CART")["gates"]["spy_vs_bill"]["reason"] == text
    assert MK.BILL_NOT_LOADED_TEXT not in set(_texts(r)) and MK.BILL_NOT_LOADED_TEXT in set(_texts(none))
    for x in r["top_watch"]["rows"]:
        assert x["bill_ok"] is False and x["bill_text"] == text and text in x["holding"] and x["tag"] != "Ready"
    # words only: with the sentence put back and the bill block aside, the two boards are the same
    same = json.loads(json.dumps(r).replace(json.dumps(text), json.dumps(MK.BILL_NOT_LOADED_TEXT)))
    a, z = {k: v for k, v in same.items() if k != "bill"}, json.loads(json.dumps(none))
    assert a == {k: v for k, v in z.items() if k != "bill"}


def test_NEGATIVE_with_no_bill_loaded_the_bill_block_is_the_old_one(W):
    old = {"loaded": False, "reason": MK.BILL_NOT_LOADED_TEXT, "value": None, "as_of": None, "source": None}
    assert W(bill=AB._no_bill)["bill"] == old == W(bill=AB.stored_bill(lambda: None))["bill"]
    x = {"a": [MK.BILL_NOT_LOADED_TEXT]}
    assert AB._say_why(x, None) is x                                    # no walk, no copy, on the live path


def test_NEGATIVE_a_reader_that_does_not_take_the_moment_is_refused_not_run_without_it(W):
    r = W(bill=lambda w: M.BillReturn(w.start, w.end, 0.0, "x", "x"))
    assert r["cards"] == [] and r["bill"]["loaded"] is False and "TypeError" in r["bill"]["reason"]


def test_the_board_hands_the_moment_it_is_judged_at_to_the_bill_reader(W):
    seen = []
    W(bill=lambda w, at: seen.append(at))
    assert seen == [NOW]


def test_NEGATIVE_splits_read_failure_blocks_with_the_tag_never_a_pass_or_a_silent_drop(W):
    """Pin updated 2026-12-25 (R2 refix): a failed splits read now BLOCKS the name (fail closed in the shared judge);
    it was a tag on a card. The name stays visible in the universe with the reason, never silently dropped."""
    def down(syms):
        raise RuntimeError("si_share_basis down")
    r = W(splits=down)
    assert "splits on file not read" in r["splits_reason"]
    el = _u(r, "CART")["eligibility"]
    assert E.SPLITS_NOT_READ_TAG in el["tags"] and el["status"] == E.BLOCKED and E.SPLITS_NOT_READ in el["reasons"]
    assert "CART" not in _syms(r)


def test_NEGATIVE_a_plain_splits_reader_with_no_per_name_record_blocks_the_card(W):
    """R2 refix 2026-12-25: `sepa.short_term.build.load_splits`-shaped answers ({SYM: rows}, no record) cannot tell a
    name never looked up from one looked up and clean, so the judge blocks it."""
    r = W(splits=lambda syms: {})
    el = _u(r, "CART")["eligibility"]
    assert el["status"] == E.BLOCKED and el["reasons"] == [E.SPLITS_NOT_READ]
    assert E.SPLIT_EVIDENCE_NOT_GIVEN_TAG in el["tags"] and "CART" not in _syms(r)
    assert "CART" in _syms(W())                                          # the control: the shared reader's records


# ── refix 2026-12-25: the DEFAULT splits reader is the one that carries the per-name record ───────────────────────
class _SplitsColl:
    """A read-only stand-in for `si_share_basis`: answers the one `$in` find, counts finds. A test input."""

    def __init__(self, docs):
        self.docs, self.finds = list(docs), []

    def find(self, q, proj=None):
        self.finds.append(q)
        ids = set(q["_id"]["$in"])
        return [copy.deepcopy(d) for d in self.docs if d["_id"] in ids]


def _default_splits(monkeypatch, docs):
    from sepa import prices
    coll = _SplitsColl(docs)
    handle = type("H", (), {"database": {SB.SPLITS_COLL: coll, SSR_COLL: type("C", (), {
        "find": lambda self, q, proj=None: []})()}})()
    monkeypatch.setattr(prices, "_get_mongo", lambda: handle)
    return AB.default_readers().splits, coll


def _elig(r):
    return {x["symbol"]: x["eligibility"] for x in r["universe"]["rows"] if x.get("eligibility") is not None}


def test_the_default_splits_reader_is_the_record_carrying_one():
    from sepa import dual_momentum as DM
    assert AB.default_readers().splits is DM.read_splits
    assert AB.default_readers().splits is not SB.load_splits, "plain lists carry no record: every name blocked"


def test_default_splits_reader_with_the_market_read_on_file_judges_the_names_as_before(W, monkeypatch, put_market):  # noqa: F811,E501
    """Pin updated 2026-12-25: the market-wide read is the proof; a name with no stored record (CART here) is judged."""
    base = W()
    read, coll = _default_splits(monkeypatch, [_split_doc(s) for s in NAMES if s != "CART"])
    put_market()
    r = W(splits=read)
    assert _elig(r) == _elig(base) and _elig(r), "same verdicts as the shared reader's fixture"
    assert _syms(r) == _syms(base) == ["CART"] and r["splits_reason"] is None
    assert len(coll.finds) == 1, "one read-only find"


def test_NEGATIVE_default_splits_reader_blocks_only_the_name_the_market_read_cannot_settle(W, monkeypatch, put_market):  # noqa: F811,E501
    base = _elig(W())
    read, coll = _default_splits(monkeypatch, [_split_doc(s) for s in NAMES])
    put_market([("CART", "2026-12-21", 1, 2), ("CART", "2026-12-21", 1, 3)])
    r = W(splits=read)
    el = _u(r, "CART")["eligibility"]
    assert el["status"] == E.BLOCKED and E.SPLITS_NOT_READ in el["reasons"]
    assert E.SPLITS_NOT_READ_TAG in el["tags"] and "CART" not in _syms(r)
    assert {k: v for k, v in _elig(r).items() if k != "CART"} == {k: v for k, v in base.items() if k != "CART"}
    assert len(coll.finds) == 1


def test_NEGATIVE_with_no_market_read_on_file_good_old_records_block_every_card_with_the_plain_reason(W, monkeypatch):
    """What runs live today: nothing sets the path, so the default reader proves no day and no card can show."""
    from sepa import split_market_read as MR
    monkeypatch.delenv(MR.ENV, raising=False)
    read, _ = _default_splits(monkeypatch, [_split_doc(s) for s in NAMES])
    r = W(splits=read)
    row = _u(r, "CART")
    assert row["eligibility"]["status"] == E.BLOCKED and row["eligibility"]["reasons"] == [E.SPLITS_NOT_READ]
    assert "old split record: its reader is not known to be complete" in row["reason"] and _syms(r) == []


def _calendar(monkeypatch, mode):
    def boom(now):
        raise RuntimeError("calendar down")
    monkeypatch.setattr(SB, "last_session", boom if mode == "raise" else (lambda now: None))


@pytest.mark.parametrize("mode", ["none", "raise"])
def test_NEGATIVE_no_house_session_reads_no_industry_active_and_no_card(W, monkeypatch, mode):
    """Dot R2 2026-12-25: the SST entry still names its own session; with no calendar that is not proof of freshness."""
    assert _syms(W()) == ["CART"]                                         # the control
    _calendar(monkeypatch, mode)
    r = W()
    assert r["state"] == "ready" and r["as_of"] is None and r["cards"] == [] and r["industries"] == []
    assert r["industries_unverified_in_trend"] == [] and r["charts"] == {}
    assert not [x for x in r["universe"]["industries_all"] if x["qualified"] or x["state"] == C.ACTIVE]
    assert not [x for x in r["universe"]["rows"] if (x["eligibility"] or {}).get("status") == E.ELIGIBLE]
    assert r["reads"]["spy_vs_bill"]["state"] == MK.UNKNOWN
    assert r["empty_reason"]["code"] == "session_not_read" and "not known" in r["empty_reason"]["text"]


def _cut(metas, last):
    """The same stored docs with every bar after `last` removed: the store was not updated that day."""
    return {s: {**m, "frame": m["frame"][[d <= last for d in B._days(m["frame"])]]} for s, m in metas.items()}


def _entry_of(entry, session):
    return {**copy.deepcopy(entry), "session": session}


@pytest.mark.parametrize("session", ["2026-12-23", "2026-12-23T00:00:00", "2026-12-28", None])
def test_NEGATIVE_an_sst_entry_of_another_session_never_replaces_the_calendars(session, entry, stock_metas, etf_metas):
    """Review 2026-12-25: with every price frame ended 12-23 and an SST entry of 12-23, the board read as of 12-23, SPY
    green, CART a card, SMH and XBI active, while the calendar said 12-24."""
    day = date(2026, 12, 23)
    r = reply(entry, _cut(stock_metas, day), _cut(etf_metas, day), sst_entry=_entry_of(entry, session))
    assert r["as_of"] == AS_OF.isoformat() and r["cards"] == [] and r["industries"] == []
    assert r["reads"]["spy_vs_bill"]["state"] == MK.UNKNOWN
    assert not [x for x in r["universe"]["industries_all"] if x["state"] == C.ACTIVE]
    got = session[:10] if session else "not known"
    assert r["sst"]["state"] == "error" and r["sst"]["reason"] == (
        f"it was built for session {got}, the last session is 2026-12-24")
    assert r["empty_reason"]["code"] == "sst_failed" and r["sst"]["reason"] in r["empty_reason"]["text"]


def test_NEGATIVE_fresh_prices_do_not_make_another_sessions_sst_list_current(W, entry):
    served = []

    def serve(e, **k):
        served.append(e)
        return SB.serve(e, **k)
    r = W(sst_entry=_entry_of(entry, "2026-12-23"), serve=serve)
    assert served == [] and r["cards"] == [] and r["sst"]["state"] == "error"
    assert r["reads"]["spy_vs_bill"]["state"] == MK.RISK_ON, "only the setups are old: the market read is today's"
    assert _u(r, "CART")["gates"]["structure"]["pass"] is False
    assert _syms(W(serve=serve)) == ["CART"] and len(served) == 1          # the control: the same entry of 12-24


def test_NEGATIVE_an_sst_entry_held_while_every_rebuild_fails_gives_no_card(entry, stock_metas, etf_metas, monkeypatch):
    """The real SST memo: it keeps answering "ready" with the 12-23 entry while each rebuild raises."""
    import time
    monkeypatch.setattr(SB, "_scan_key", lambda: (1, 2))
    monkeypatch.setattr(SB, "_memo", {("2026-12-23", "(1, 2)"): {**_entry_of(entry, "2026-12-23"),
                                                                "built_ts": time.time()}})
    monkeypatch.setattr(SB, "_failures", {})
    monkeypatch.setattr(SB, "_spawn", lambda fn, name: fn())

    def down():
        raise RuntimeError("store down")
    states = []

    def sst(now):
        got = SB.cached_or_warm(now=now, builder=down)
        states.append((got["state"], got["entry"]["session"]))
        return got
    for _ in range(3):
        r = reply(entry, stock_metas, etf_metas, sst=sst)
        assert r["cards"] == [] and r["as_of"] == AS_OF.isoformat() and r["empty_reason"]["code"] == "sst_failed"
    assert states == [("ready", "2026-12-23")] * 3


def test_NEGATIVE_default_splits_reader_failed_read_blocks_every_name(W, monkeypatch):
    from sepa import prices
    monkeypatch.setattr(prices, "_get_mongo", lambda: None)               # the store cannot be read
    r = W(splits=AB.default_readers().splits)
    assert "splits on file not read" in r["splits_reason"]
    got = _elig(r)
    assert got and all(v["status"] == E.BLOCKED and E.SPLITS_NOT_READ in v["reasons"] for v in got.values())
    assert r["cards"] == []


def test_build_fetches_nothing_and_writes_nothing(entry, stock_metas, etf_metas, monkeypatch):
    import pathlib

    import pymongo.collection
    from sepa import market_regime as MR
    from sepa import prices

    def boom(*a, **k):
        raise AssertionError("forbidden call")
    rd = world(entry, stock_metas, etf_metas)
    real_open = builtins.open

    def guarded_open(file, mode="r", *a, **k):
        if any(ch in mode for ch in "wax+"):
            raise AssertionError(f"write to {file}")
        return real_open(file, mode, *a, **k)
    monkeypatch.setattr(builtins, "open", guarded_open)
    monkeypatch.setattr(pathlib.Path, "write_text", boom)
    monkeypatch.setattr(pathlib.Path, "write_bytes", boom)
    monkeypatch.setattr(socket.socket, "connect", boom)
    monkeypatch.setattr(prices, "load_prices", boom)
    monkeypatch.setattr(MR, "regime", boom)
    monkeypatch.setattr(SB, "current_regime", boom)
    for n in ("insert_one", "insert_many", "update_one", "update_many", "replace_one", "delete_one", "delete_many",
              "bulk_write", "find_one_and_update", "create_index"):
        monkeypatch.setattr(pymongo.collection.Collection, n, boom)
    r = AB.build_reply(now=NOW, readers=rd)
    assert r["state"] == "ready" and _syms(r) == ["CART"]


def test_the_memo_builds_once_per_key(entry, stock_metas, etf_metas, monkeypatch):
    n = []
    rd = world(entry, stock_metas, etf_metas)
    real = AB.heavy

    def counted(**k):
        n.append(1)
        return real(**k)
    monkeypatch.setattr(AB, "heavy", counted)
    monkeypatch.setattr(AB, "default_readers", lambda: rd)
    monkeypatch.setattr(AB, "_memo", {})
    monkeypatch.setattr(SB, "_scan_key", lambda: (1, 2))
    a = AB.build_reply(now=NOW)
    b = AB.build_reply(now=NOW)
    assert len(n) == 1 and _syms(a) == _syms(b) == ["CART"]
    monkeypatch.setattr(SB, "_scan_key", lambda: (1, 3))
    AB.build_reply(now=NOW)
    assert len(n) == 2 and len(AB._memo) == 1
    monkeypatch.setattr(AB, "_splits_key", lambda: "other evidence")        # stored split evidence changed
    AB.build_reply(now=NOW)
    assert len(n) == 3 and len(AB._memo) == 1


def test_NEGATIVE_a_failed_splits_read_is_never_kept_in_the_memo(entry, stock_metas, etf_metas, monkeypatch):
    def down(syms):
        raise RuntimeError("down")
    rd = world(entry, stock_metas, etf_metas, splits=down)
    monkeypatch.setattr(AB, "default_readers", lambda: rd)
    monkeypatch.setattr(AB, "_memo", {})
    monkeypatch.setattr(SB, "_scan_key", lambda: (1, 2))
    assert AB.build_reply(now=NOW)["cards"] == [] and AB._memo == {}
    rd.splits = splits_on_file
    assert _syms(AB.build_reply(now=NOW)) == ["CART"]


# ═══════════════════════════════════════════════ the market reads ═════════════════════════════════════════════════
def test_house_market_state_never_reads_a_cold_cache(monkeypatch):
    from sepa import market_regime as MR
    from setups import universe as U

    def boom():
        raise AssertionError("is_bull_regime called on a cold cache")
    monkeypatch.setattr(U, "is_bull_regime", boom)
    monkeypatch.setattr(MR, "_CACHE", {"ts": 0.0, "value": None})
    assert MK.house_market_state()["state"] == F.REGIME_UNKNOWN
    monkeypatch.setattr(MR, "_CACHE", {"ts": 1000.0, "value": None})
    assert MK.house_market_state(clock=lambda: 1001.0)["state"] == F.REGIME_UNKNOWN, "a fresh stamp with no value"
    monkeypatch.setattr(MR, "_CACHE", {"ts": 1000.0, "value": {"label": "uptrend"}})
    got = MK.house_market_state(clock=lambda: 1000.0 + MR._CACHE_TTL_SEC)
    assert got["state"] == F.REGIME_UNKNOWN and got["read"] is False and got["reason"] == MK.NOT_READ


@pytest.mark.parametrize("bull,state", [(True, F.REGIME_OK), (False, F.REGIME_CORRECTION),
                                        (None, F.REGIME_UNKNOWN)])
def test_house_market_state_reads_a_fresh_cache_through_is_bull_regime(monkeypatch, bull, state):
    from sepa import market_regime as MR
    from setups import universe as U
    monkeypatch.setattr(U, "is_bull_regime", lambda: bull)
    monkeypatch.setattr(MR, "_CACHE", {"ts": 1000.0, "value": {"label": "x"}})
    got = MK.house_market_state(clock=lambda: 1000.0 + MR._CACHE_TTL_SEC - 1)
    assert got["state"] == state and got["read"] is True
    assert MK.market_ok(got) is (state == F.REGIME_OK)


def _sm(price, total=None):
    w = M.Window(date(2025, 12, 23), date(2026, 11, 24), date(2026, 12, 24))
    return M.SeriesMomentum("SPY", w, M.PriceReturn(w.start, w.end, price),
                            M.TotalReturn(w.start, w.end, total), {}, 300), w


def test_spy_vs_bill_three_states_and_price_return_never_reads_defensive():
    s, w = _sm(0.045)
    assert MK.spy_vs_bill(s, M.BillReturn(w.start, w.end, 0.03))["state"] == MK.RISK_ON
    lo = MK.spy_vs_bill(s, M.BillReturn(w.start, w.end, 0.05))
    assert lo["state"] == MK.UNKNOWN and "dividends not counted" in lo["reason"]
    none = MK.spy_vs_bill(s, None)
    assert none["state"] == MK.UNKNOWN and none["reason"] == MK.BILL_NOT_LOADED_TEXT
    t, w = _sm(0.045, total=0.04)
    assert MK.spy_vs_bill(t, M.BillReturn(w.start, w.end, 0.05))["state"] == MK.DEFENSIVE
    assert MK.spy_vs_bill(None, None)["state"] == MK.UNKNOWN
    assert not MK.spy_bill_ok({"state": MK.UNKNOWN}) and not MK.spy_bill_ok({"state": MK.DEFENSIVE})


# ════════════════════════════════════════════════════ the route ═══════════════════════════════════════════════════
HDR = {"X-User-Email": "reader@example.com"}


@pytest.fixture
def client():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from sepa.antonacci import api as A
    app = FastAPI()
    app.include_router(A.router)
    return TestClient(app)


def test_flag_is_off_by_default_and_off_reads_nothing(client, monkeypatch):
    from sepa.antonacci import api as A
    assert K.ANTONACCI_ON is False and K.antonacci_on() is False

    def boom(*a, **k):
        raise AssertionError("read while the switch is off")
    monkeypatch.setattr(AB, "build_reply", boom)
    rd = AB.Readers(sst=boom, serve=boom, scan=boom, imap=boom, load=boom, splits=boom, market=boom)
    assert A.antonacci_reply(readers=rd) == {"state": "off"}
    assert client.get("/sepa/antonacci", headers=HDR).json() == {"state": "off"}


def test_NEGATIVE_signed_out_requests_are_refused(client):
    assert client.get("/sepa/antonacci").status_code == 401


def test_flag_on_is_read_at_call_time_and_serves_the_board(client, monkeypatch, entry, stock_metas, etf_metas):
    from sepa.antonacci import api as A
    rd = world(entry, stock_metas, etf_metas)
    monkeypatch.setattr(K, "ANTONACCI_ON", True)
    j = A.antonacci_reply(now=NOW, readers=rd)
    assert j["state"] == "ready" and _syms(j) == ["CART"]
    json.dumps(j, allow_nan=False)
    seen = []
    monkeypatch.setattr(AB, "build_reply", lambda **k: seen.append(k) or {"state": "ready", "cards": []})
    assert client.get("/sepa/antonacci?industry_filter=true", headers=HDR).json()["state"] == "ready"
    assert seen[-1]["industry_filter"] is True
    monkeypatch.setattr(K, "ANTONACCI_ON", False)
    assert client.get("/sepa/antonacci", headers=HDR).json() == {"state": "off"}


def test_importing_the_route_loads_no_build_and_no_sepa_short_term():
    code = ("import sys; import sepa.antonacci.api; "
            "bad = [m for m in sys.modules if m.startswith('sepa.short_term') or m == 'sepa.antonacci.build' "
            "or m == 'sepa.scanner']; print(bad); sys.exit(1 if bad else 0)")
    p = subprocess.run([sys.executable, "-c", code], cwd=str(Path(__file__).resolve().parents[1]),
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr


# ═════════════════════════════ refix 2026-12-25: unverified-but-in-trend, pivot date, scan not mutated ═════════════
def test_NEGATIVE_unverified_rows_whose_etf_is_not_in_trend_still_read_no_industry(W):
    """XOP is inactive in the frozen bars: an unverified XOP alone is not 'in trend', so the reason stays the old one."""
    imap = {"Oil & Gas E&P": _row("Oil & Gas E&P", "XOP", True, "unverified")}
    r = W(imap=imap)
    assert r["empty_reason"]["code"] == "no_industry" and r["empty_reason"]["text"] == "no industry in trend"
    assert r["industries_unverified_in_trend"] == [] and r["industries_unverified_in_trend_n"] == 0
    assert "XOP" not in r["charts"]


def test_NEGATIVE_a_verified_qualifying_industry_is_never_listed_as_unverified(W):
    imap = _imap()
    imap["Semiconductors"] = _row("Semiconductors", "SMH", False, "unverified")
    r = W(imap=imap)
    assert [x["etf"] for x in r["industries"]] == ["XBI"]
    assert [x["etf"] for x in r["industries_unverified_in_trend"]] == ["SMH"]
    assert r["industries_unverified_in_trend"][0]["note"] == CAND.UNVERIFIED_ROW_NOTE
    assert r["industries_unverified_in_trend"][0]["qualified"] is False


def test_unverified_in_trend_never_passes_the_industry_gate(W):
    r = W(imap=_imap("unverified"))
    assert r["cards"] == [] and r["folds"]["blocked_by_market"] == [] and r["folds"]["needs_deal_check"] == []
    assert _u(r, "CART")["gates"]["industry"] == {"pass": False, "reason": "fund holdings not verified"}


def test_empty_reason_unverified_comes_only_after_the_market_reasons(W):
    r = W(imap=_imap("unverified"), bill=AB._no_bill)
    assert r["empty_reason"]["code"] == "bill_not_loaded"


def test_card_and_fold_rows_carry_the_sst_rows_own_pivot_date(W, entry):
    """Refix 2026-12-25: MCP's stable id (`ant:{rules}:{SYM}:{rule}:{pivot date}`) reads `pivot_set_on`."""
    from mcp_rs import lists as L
    sst = served_row(entry, "CART", "SST-5W")
    piv = (sst.get("facts") or {}).get("pivot_set_on")
    assert piv, "SST-5W stores its pivot day"
    want = CAND._day(piv).isoformat()
    r = W()
    c = next(x for x in r["cards"] if x["symbol"] == "CART")
    assert c["pivot_set_on"] == want
    assert L.ant_candidate_id(r["rules_version"], c) == f"ant:{r['rules_version']}:CART:SST-5W:{want}"
    m = W(market=lambda: {"state": F.REGIME_CORRECTION, "reason": MK.CORRECTION_TEXT})
    f = next(x for x in m["folds"]["blocked_by_market"] if x["symbol"] == "CART")
    assert f["pivot_set_on"] == want and L.ant_candidate_id(m["rules_version"], f) is not None
    d = W(deals_doc=EMPTY)
    f = next(x for x in d["folds"]["needs_deal_check"] if x["symbol"] == "CART")
    assert f["pivot_set_on"] == want


def test_NEGATIVE_a_row_without_a_pivot_day_serves_none_never_a_guess(W, entry):
    e = copy.deepcopy(entry)
    for row in e["rows"]:
        for k in ("facts",):
            if isinstance(row.get(k), dict):
                row[k].pop("pivot_set_on", None)
        for sub in row.values():
            if isinstance(sub, dict) and isinstance(sub.get("facts"), dict):
                sub["facts"].pop("pivot_set_on", None)
    assert "pivot_set_on" not in json.dumps(e, default=str)
    r = W(sst_entry=e)
    # Pin updated 2026-12-25 (refix: one deal answer, one reading). The file's no-deal review cannot be dated against
    # a row with no pivot day (`sepa.deal_status.for_pivot`), so CART waits in "Needs a deal check", as on SST.
    assert r["cards"] == [], "a no-deal review never clears a row with no pivot day"
    f = [x for x in r["folds"]["needs_deal_check"] if x["symbol"] == "CART"]
    assert len(f) == 1 and f[0]["pivot_set_on"] is None
    assert "cannot be dated" in _u(r, "CART")["gates"]["deal_check"]["reason"]


def test_NEGATIVE_iso_day_reads_none_and_garbage_as_none():
    assert CAND._iso_day(None) is None and CAND._iso_day("not a day") is None
    assert CAND._iso_day(date(2026, 11, 2)) == "2026-11-02" and CAND._iso_day("2026-11-02T00:00:00") == "2026-11-02"


def test_build_never_mutates_the_shared_scan_parse(W):
    """The audit behind AUDITED_SHARED_CALLERS['sepa/antonacci/build.py'] (tests/test_scan_offloop_2026_09_30.py):
    the scan (SST's `_load_scan` = `scanner.load_latest_shared`) is read, never written, through the whole reply and
    its JSON clean."""
    from sepa.short_term.api import clean
    scan = {"all_results": _scan_rows(), "generated_at": 1798146082}
    before = copy.deepcopy(scan)
    out = clean(W(scan=scan))
    json.dumps(out)
    assert scan == before
    # and the reply holds no live reference into it: changing the reply leaves the scan alone
    out = W(scan=scan)
    for c in out["cards"]:
        sb = (c.get("drawer") or {}).get("stockbee") or {}
        if isinstance(sb.get("history"), dict) and isinstance(sb["history"].get("rev_q_series"), list):
            sb["history"]["rev_q_series"].append(-1)
        vol = (c.get("drawer") or {}).get("volume") or {}
        if isinstance(vol.get("scan"), dict):
            vol["scan"]["poked"] = True
    assert scan == before or pytest.fail("a reply field aliases the shared scan row")
