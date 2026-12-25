"""SEPA Short Term — deal status on the rows [his answer 4, 2026-12-24].

His words: "Deal filter needs as-of evidence and pending target classification across SST, DM and Antonacci,
independent of price pinning." and "unknown deal status belongs in Needs a Deal Check, never top card."

Regression: on 2026-12-24 the deployed list served MOD (SST-PP, pivot 254.36 / stop 251.34) and CART (SST-5W, pivot
58.34 / stop 55.59) as Ready with "only the market blocks this", no deal on file. MOD is the target of Samsung's
$267.35 cash deal (SEC acceptance 2026-12-09 09:17 ET); CART of DoorDash's $65.00 cash-and-stock deal (2026-10-29
07:21 ET). Both are now on file and blocked with their filing; neither can ever be Ready or Buy-ready. A name nobody
checked is never Ready either: it waits at Watch flagged `needs_deal_check` (the page's "Needs a deal check" fold).

The bars are the price_cache docs frozen read-only on 2026-12-24 (tests/fixtures/deals/). THESE NAMES CANNOT CHOOSE A
NUMBER. NEGATIVE cases are mandatory (Rule #6).
"""
from __future__ import annotations

import copy
from datetime import date

import pytest

from tests import _sst_fixtures as FX
from sepa import deal_status as DS
from sepa.short_term import build as BLD
from sepa.short_term import deals as D
from sepa.short_term import filters as F

DEALS_DIR = FX.FIXTURE_DIR.parent / "deals"
AS_OF = date(2026, 12, 24)
NAMES = ("MOD", "CART")
RS = {"MOD": 89, "CART": 90}
EMPTY = {"schema": D.SCHEMA, "reviewed_at": "2026-12-24", "records": []}
NO_STORE = {"next": {}, "last": {}, "dilution": {}, "errors": {}}


def _scan():
    rows = [{"symbol": s, "rs_rank": RS[s], "is_etf": False, "is_candidate": False, "last_close": None,
             "trend": {"passed": 7, "pass_all": False, "checks": {"rs_rank_at_least_70": True}},
             "stage": {"stage": 2}, "entry_exit": {}} for s in NAMES]
    return {"generated_at": 1798146082, "all_results": rows, "permanent_failures": []}


@pytest.fixture(scope="module")
def entry():
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(FX, "FIXTURE_DIR", DEALS_DIR)
        metas = {s: FX.meta(s) for s in NAMES}
    return BLD.build(scan_fn=_scan, load_fn=lambda syms: {s: metas[s] for s in syms if s in metas},
                     deals_doc=EMPTY, as_of=AS_OF, session=AS_OF, etf_list=("SPY", "QQQ", "IWM"),
                     gather_fn=lambda syms: copy.deepcopy(NO_STORE))


def _rows(reply):
    return [r for sec in reply["sections"] for st in F.LISTED for r in sec[st]]


def _row(reply, sym, rule):
    got = [r for r in _rows(reply) if r["symbol"] == sym and r["rule"] == rule]
    assert len(got) <= 1
    return got[0] if got else None


def _cleared():
    """MOD and CART with a record that never blocks: the geometry alone, as the deployed list read them. [2026-12-25: an
    acquirer note, not a dated no-deal review: a review clears a row only from the day its pivot was set, and MOD's
    SST-PP row stores no pivot date, so a review could not clear it (tests/test_deal_sweep_2026_12_25.py).]"""
    recs = [{"symbol": s, "status": D.ACQUIRER, "role": "acquirer", "known_from": "2026-12-01T00:00:00Z",
             "evidence": []} for s in NAMES]
    return {"schema": D.SCHEMA, "reviewed_at": "2026-12-24", "records": recs}


def _codes(r):
    return [c["code"] for c in r["caps"]]


# ═════════════════════════════════════ the frozen geometry: what the deployed list served ═════════════════════════
def test_the_frozen_bars_read_the_two_rows_that_were_only_market_blocked(entry):
    r = BLD.serve(entry, regime="correction", deals_doc=_cleared())
    mod, cart = _row(r, "MOD", "SST-PP"), _row(r, "CART", "SST-5W")
    assert (mod["pivot"], mod["stop"], mod["state_uncapped"]) == (pytest.approx(254.36), pytest.approx(251.34), "ready")
    assert (cart["pivot"], cart["stop"], cart["state_uncapped"]) == (pytest.approx(58.34), pytest.approx(55.59),
                                                                    "ready")
    for x in (mod, cart):
        assert x["state"] == "watch" and x["market_only_block"] is True
        assert "only the market blocks this" in x["reasons"]


# ═════════════════════════════════════════ now: deal-blocked with the filing ══════════════════════════════════════
def test_mod_and_cart_are_deal_blocked_with_evidence_not_market_blocked(entry):
    r = BLD.serve(entry, regime="correction", switches={"F1": False})
    mod, cart = _row(r, "MOD", "SST-PP"), _row(r, "CART", "SST-5W")
    assert mod["state"] == cart["state"] == "watch"
    assert mod["market_only_block"] is False and cart["market_only_block"] is False
    assert "only the market blocks this" not in mod["reasons"] + cart["reasons"]
    assert F.C_DEAL in _codes(mod) and "cash deal pending" in mod["reasons"]
    assert F.C_MIXED in _codes(cart) and "cash-and-stock deal pending" in cart["reasons"]
    for x, acc in ((mod, "0001104659-26-135799"), (cart, "0001792789-26-000062")):
        ev = x["deal"]["evidence"]
        assert ev["accession"] == acc and ev["url"] == x["deal"]["evidence_url"]
        assert x["deal"]["check"] == DS.PENDING_TARGET and x["needs_deal_check"] is False
    assert (mod["deal"]["kind"], cart["deal"]["kind"]) == ("cash", "mixed")


@pytest.mark.parametrize("reg", ["correction", "not_correction", "unknown"])
@pytest.mark.parametrize("f1", [True, False])
def test_NEGATIVE_a_pending_target_is_never_ready_in_any_market_or_switch(entry, reg, f1):
    r = BLD.serve(entry, regime=reg, switches={"F1": f1})
    for sec in r["sections"]:
        for st in ("ready", "buy_ready"):
            assert not [x for x in sec[st] if x["symbol"] in NAMES], (reg, f1, st)
    mod = _row(r, "MOD", "SST-PP")
    assert (mod is None) == f1, "a pending cash deal is hidden by F1; with F1 off it is Watch, never higher"
    cart = _row(r, "CART", "SST-5W")
    assert cart is not None and cart["state"] == "watch", "a mixed deal is never hidden, always Watch with its reason"


def test_NEGATIVE_without_the_records_the_same_rows_would_be_ready_in_a_bull_market(entry):
    """The mutation proof: only the deal record keeps them out of Ready once the market turns."""
    r = BLD.serve(entry, regime="not_correction", deals_doc=_cleared())
    assert _row(r, "MOD", "SST-PP")["state"] == "ready" and _row(r, "CART", "SST-5W")["state"] == "ready"


def test_NEGATIVE_one_day_before_acceptance_the_deal_is_not_known_and_the_row_needs_a_deal_check(entry):
    e = dict(entry, as_of_fixed="2026-12-08")
    mod = _row(BLD.serve(e, regime="not_correction"), "MOD", "SST-PP")
    assert mod["deal"]["status"] == D.NOT_CHECKED and mod["deal"]["check"] == DS.NOT_CHECKED
    assert mod["state"] == "watch" and mod["needs_deal_check"] is True
    assert F.C_UNCHECKED in _codes(mod) and F.C_DEAL not in _codes(mod)
    e9 = dict(entry, as_of_fixed="2026-12-09")
    assert F.C_DEAL in _codes(_row(BLD.serve(e9, regime="not_correction", switches={"F1": False}), "MOD", "SST-PP"))


# ═════════════════════════════════════════════ not checked: the fold ═══════════════════════════════════════════════
def test_an_unchecked_name_is_never_ready_and_goes_to_needs_a_deal_check(entry):
    r = BLD.serve(entry, regime="not_correction", deals_doc=EMPTY)
    mod, cart = _row(r, "MOD", "SST-PP"), _row(r, "CART", "SST-5W")
    for x in (mod, cart):
        assert x["state"] == x["state_uncapped"] == "watch" and x["state_detected"] == "ready"
        assert x["needs_deal_check"] is True and x["deal"]["check"] == DS.NOT_CHECKED
        assert "deal not checked" in x["reasons"] and "deal not checked" not in x["tags"]
    assert r["needs_deal_check_n"] == sum(s["needs_deal_check_n"] for s in r["sections"]) >= 2


def test_NEGATIVE_a_row_held_by_its_own_geometry_is_not_put_in_the_deal_check_fold(entry):
    """CART SST-MO: stop already hit on 2026-12-04 — Watch on its own; a deal check would not make it Ready."""
    r = BLD.serve(entry, regime="not_correction", deals_doc=EMPTY)
    mo = _row(r, "CART", "SST-MO")
    assert mo["state"] == "watch" and mo["needs_deal_check"] is False
    assert "stop already hit on 2026-12-04" in mo["reasons"]


def test_NEGATIVE_in_a_correction_an_unchecked_row_is_not_said_to_be_only_market_blocked(entry):
    """The check is still owed in a correction (the fold keeps it); the market is no longer the only block."""
    r = BLD.serve(entry, regime="correction", deals_doc=EMPTY)
    mod = _row(r, "MOD", "SST-PP")
    assert mod["market_only_block"] is False and mod["needs_deal_check"] is True
    assert "only the market blocks this" not in mod["reasons"] and "market in correction" in mod["reasons"]


# ═════════════════════════════════════ BMBL: blocked regardless of geometry ═══════════════════════════════════════
@pytest.mark.parametrize("state", ["ready", "buy_ready"])
@pytest.mark.parametrize("reg", ["not_correction", "unknown"])
def test_bmbl_is_blocked_whatever_its_geometry(state, reg):
    d = D.status("BMBL", AS_OF, last=6.0)
    row = {"symbol": "BMBL", "rule": "SST-MO", "state": state, "sub": None, "pivot": 6.04, "stop": 5.96,
           "last_close": 6.05 if state == "buy_ready" else 6.0, "rs": 90, "facts": {}, "reasons": [],
           "cross": {"state": "crossed" if state == "buy_ready" else "not_crossed"},
           "trend200": {"falling": False, "price_under": False}, "liquidity": {"liquid": True, "known": True}}
    r = F.cap(row, d, reg)
    assert r["state"] == "watch" and "cash deal pending" in r["reasons"] and F.C_DEAL in _codes(r)
    assert r["deal_check"]["status"] == DS.PENDING_TARGET and r["deal_check"]["kind"] == "cash"
    assert r["needs_deal_check"] is False
    out = F.apply("1", [r], {"F1": False}, reg)
    assert [x["symbol"] for x in out["watch"]] == ["BMBL"] and not out["ready"] and not out["buy_ready"]


# ═════════════════════════════════════ independent of price; the tripwire is a tag ════════════════════════════════
def test_NEGATIVE_the_deal_check_never_reads_the_price():
    a, b = D.status("CART", AS_OF, last=1.0), D.status("CART", AS_OF, last=500.0)
    assert a["check"] == b["check"] and a["status"] == b["status"] == D.MIXED


def test_the_tripwire_stays_a_separate_tag_on_an_unchecked_name():
    row = {"symbol": "ZZZ", "rule": "SST-PP", "state": "ready", "sub": None, "pivot": 10.0, "stop": 9.6,
           "last_close": 9.9, "rs": 90, "facts": {}, "reasons": [], "cross": {"state": "not_crossed"},
           "trend200": {"falling": False, "price_under": False}, "liquidity": {"liquid": True, "known": True}}
    hit = F.cap(row, {"status": D.NOT_CHECKED, "tripwire": {"fired": True}}, "not_correction")
    assert _codes(hit) == [F.C_UNCHECKED, F.C_TRIP] and hit["needs_deal_check"] is True
    miss = F.cap(row, {"status": D.NOT_CHECKED, "tripwire": {"fired": False}}, "not_correction")
    assert _codes(miss) == [F.C_UNCHECKED]
    cleared = F.cap(row, {"status": D.NO_DEAL_FOUND, "tripwire": {"fired": True}}, "not_correction")
    assert cleared["state"] == "ready" and F.C_TRIP not in _codes(cleared), "a dated review outranks the hint"


@pytest.mark.parametrize("st,code", [(D.STOCK, F.C_STOCK), (D.MIXED, F.C_MIXED), (D.COMPLETED, F.C_COMPLETED),
                                     (D.SUSPECT, F.C_SUSPECT), (D.CONTESTED, F.C_CONTESTED)])
def test_NEGATIVE_every_blocking_record_caps_the_row(st, code):
    row = {"symbol": "ZZZ", "rule": "SST-5W", "state": "ready", "sub": None, "pivot": 10.0, "stop": 9.6,
           "last_close": 9.9, "rs": 90, "facts": {}, "reasons": [], "cross": {"state": "not_crossed"},
           "trend200": {"falling": False, "price_under": False}, "liquidity": {"liquid": True, "known": True}}
    r = F.cap(row, {"status": st, "tripwire": {"fired": False}}, "not_correction")
    assert r["state"] == "watch" and code in _codes(r) and r["needs_deal_check"] is False


@pytest.mark.parametrize("st", [D.NO_DEAL_FOUND, D.ACQUIRER, D.TERMINATED])
def test_a_reviewed_clear_acquirer_or_terminated_name_may_be_ready(st):
    row = {"symbol": "ZZZ", "rule": "SST-5W", "state": "ready", "sub": None, "pivot": 10.0, "stop": 9.6,
           "last_close": 9.9, "rs": 90, "facts": {}, "reasons": [], "cross": {"state": "not_crossed"},
           "trend200": {"falling": False, "price_under": False}, "liquidity": {"liquid": True, "known": True}}
    r = F.cap(row, {"status": st, "tripwire": {"fired": False}}, "not_correction")
    assert r["state"] == "ready" and not [c for c in _codes(r) if c in F.DEAL_CODES]
