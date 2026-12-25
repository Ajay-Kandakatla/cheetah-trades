"""2026-12-25 — the SEC deal sweep of the 53 market-blocked SEPA Short Term names, and the deal-check fixes.

Pinned here:
  * the merge: QGEN filed as a pending cash target with its SEC acceptance (2026-10-21 18:11:13 ET), 49 names filed as
    dated no-deal reviews (2026-12-25, SEC filing index + full-text search, the sweep's caveats copied), Agilent (A) NOT
    filed (an item 5.01 8-K nobody could open: `open_reads`), MOD and CART unchanged;
  * (a) a no-deal review clears a setup row only when dated on or after the day the row's pivot was set; no pivot date =
    not_checked; the row text names the review day;
  * (b) a date-only string is that ET day (23:59:59), never 00:00 UTC; a bad string is refused;
  * (c) the strict-card chip for stock, mixed and completed deals (a warning only);
  * (d) the validator refuses a terminated / completed record with no dated history and undated terms text; terms are
    cut by date;
  * (e) the rules text says when the deal status is read; (f) the cross.py docstring wording.
NEGATIVE cases are mandatory (Rule #6). The sweep's own files live in a session scratchpad: the one test that compares
the file with them is skipped when they are not there.
"""
from __future__ import annotations

import copy
import inspect
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from tests import _sst_fixtures as FX
from sepa import deal_status as DS
from sepa.short_term import build as BLD
from sepa.short_term import cross as CX
from sepa.short_term import deals as D
from sepa.short_term import filters as F
from sepa.short_term import rules as R

UTC = timezone.utc
REPO = Path(__file__).resolve().parents[2]
SWEEP = Path("/private/tmp/claude-501/s/154734064009/scratchpad/deal_sweep")
QGEN_AT = datetime(2026, 10, 21, 22, 11, 13, tzinfo=UTC)
SWEPT_AT = "2026-12-25T06:14:53Z"
CLEAR_49 = {"AJG", "BAX", "BBIO", "CCK", "CURB", "CUZ", "CVSA", "CWST", "CXT", "DFTX", "ECL", "ELVN", "EW", "EXEL",
            "EXPD", "EXPO", "EXR", "FAST", "FCN", "FTRE", "GPN", "HALO", "HURN", "IDXX", "IEX", "ILMN", "LIVN", "MANE",
            "MEDP", "META", "MMM", "MO", "MRSH", "MSCI", "MTD", "PFGC", "SIGI", "SMA", "SNX", "SPGI", "SPHR", "STE",
            "TFX", "USFD", "VEEV", "WEC", "WM", "XMTR", "ZBH"}
DEALS_DIR = FX.FIXTURE_DIR.parent / "deals"
NAMES = ("MOD", "CART")
NO_STORE = {"next": {}, "last": {}, "dilution": {}, "errors": {}}


def _doc(*records, **top):
    return {"schema": DS.SCHEMA, "reviewed_at": "2026-12-25", "records": list(records), **top}


def _review(sym, at):
    return {"symbol": sym, "status": DS.NO_DEAL_FOUND, "role": "unknown", "known_from": at, "evidence": []}


def _row(sym="ZZZ", rule="SST-5W", pivot_set_on=None, state="ready"):
    return {"symbol": sym, "rule": rule, "state": state, "sub": None, "pivot": 10.0, "stop": 9.6, "last_close": 9.9,
            "rs": 90, "facts": {"pivot_set_on": pivot_set_on} if pivot_set_on is not None else {}, "reasons": [],
            "cross": {"state": "not_crossed"}, "trend200": {"falling": False, "price_under": False},
            "liquidity": {"liquid": True, "known": True}}


@pytest.fixture(scope="module")
def recs():
    return DS.records(DS.load())


# ══════════════════════════════════════════════ the merge ══════════════════════════════════════════════════════════
def test_the_53_names_are_all_accounted_for(recs):
    doc = DS.load()
    assert {s for s in CLEAR_49 if recs[s]["status"] == DS.NO_DEAL_FOUND} == CLEAR_49
    assert len(CLEAR_49) == 49
    assert {"QGEN", "MOD", "CART"} <= set(recs) and "A" not in recs
    assert [o["symbol"] for o in doc["open_reads"]] == ["A"]


def test_qgen_is_a_pending_cash_target_from_its_sec_acceptance(recs):
    q = recs["QGEN"]
    assert (q["status"], q["type"], q["role"], q["first_public_at"]) == (DS.CONFIRMED_CASH, "cash", "target",
                                                                         "2026-10-21T22:11:13Z")
    assert q["status_history"][0]["accession"] == q["evidence"][0]["accession"] == "0000950103-26-015981"
    assert q["evidence"][0]["form"] == "SC14D9C" and q["cik"] == "0001015820"
    assert "Crown NL Bidco" in q["acquirer"]
    s = DS.deal_status("QGEN", date(2026, 12, 25))
    assert (s["status"], s["kind"], s["never_ready"]) == (DS.PENDING_TARGET, "cash", True)
    assert s["evidence"]["accepted_at"] == "2026-10-21T18:11:13-04:00" and "46.50" in s["evidence"]["consideration"]
    assert D.CHIP_TEXT[D.CONFIRMED_CASH] == D.status("QGEN", date(2026, 12, 25))["chip"]


def test_NEGATIVE_qgen_is_not_known_one_second_before_acceptance_nor_on_the_day_before():
    assert DS.deal_status("QGEN", QGEN_AT - timedelta(seconds=1))["status"] == DS.NOT_CHECKED
    assert DS.deal_status("QGEN", QGEN_AT)["status"] == DS.PENDING_TARGET
    assert DS.deal_status("QGEN", date(2026, 10, 20))["status"] == DS.NOT_CHECKED


def test_NEGATIVE_qgen_euro_terms_are_never_compared_with_the_dollar_price():
    """EUR 46.50 is not a USD cash price: no 'trading above terms' read is made, whatever the last price."""
    s = D.status("QGEN", date(2026, 12, 25), last=99.0)
    assert s["status"] == D.CONFIRMED_CASH and s["cash_per_share"] is None and s["last_vs_terms_pct"] is None


def test_agilent_is_not_filed_clear_an_unread_item_5_01_8k_waits_for_a_manual_read():
    o = DS.load()["open_reads"][0]
    assert (o["symbol"], o["status"], o["form"], o["items"], o["accession"], o["filed"]) == (
        "A", DS.NOT_CHECKED, "8-K", "5.01", "0001193125-26-142101", "2026-04-03")
    assert "manual read" in o["why"] and "403" in o["sweep_note"]
    s = DS.deal_status("A", date(2026, 12, 25))
    assert (s["status"], s["never_ready"]) == (DS.NOT_CHECKED, True)


def test_the_no_deal_reviews_are_dated_with_method_and_caveats(recs):
    for sym in CLEAR_49:
        r = recs[sym]
        assert (r["reviewed_at"], r["known_from"], r["method"]) == ("2026-12-25", SWEPT_AT,
                                                                   "SEC filing index + full-text search"), sym
        assert r["caveats"] and r["checked_through"] and not r["status_history"] and not r["terms_history"]
        assert r["first_public_at"] is None and r["evidence"][0]["accepted_at"] is None
    assert sum("403" in recs[s]["caveats"] for s in CLEAR_49) == 42, "the sweep's 403 caveats are copied (42 of 49)"


@pytest.mark.skipif(not (SWEEP / "result.json").exists(), reason="the sweep's scratch files are not on this machine")
def test_the_file_copies_the_sweep_verbatim():
    res = json.loads((SWEEP / "result.json").read_text())
    names = json.loads((SWEEP / "names53.json").read_text())
    rr = DS.records(DS.load())
    assert set(res) == set(names) == CLEAR_49 | {"A", "QGEN", "MOD", "CART"}
    for sym in CLEAR_49:
        assert rr[sym]["caveats"] == res[sym]["note"] and rr[sym]["checked_through"] == res[sym]["checked_through"]
        assert rr[sym]["evidence"][0]["url"] == res[sym].get("url")
    q = res["QGEN"]
    assert DS._parse(q["accepted_at"]) == DS._parse(rr["QGEN"]["first_public_at"])
    assert (rr["QGEN"]["evidence"][0]["accession"], rr["QGEN"]["evidence"][0]["url"]) == (q["accession"], q["url"])
    assert DS.load()["open_reads"][0]["sweep_note"] == res["A"]["note"]
    for sym in ("MOD", "CART"):
        ev = {e["accession"]: e["accepted_at"] for e in rr[sym]["evidence"]}
        assert DS._parse(ev[res[sym]["accession"]]) == DS._parse(res[sym]["accepted_at"]), sym


def test_mod_and_cart_still_read_their_filing_with_dated_terms(recs):
    for sym, acc, at in (("MOD", "0001104659-26-135799", "2026-12-09T14:17:00Z"),
                         ("CART", "0001792789-26-000062", "2026-10-29T11:21:00Z")):
        r = recs[sym]
        assert "consideration" not in r and r["terms_history"][0]["consideration"]
        assert (r["first_public_at"], r["status_history"][0]["accession"]) == (at, acc)
    assert "267.35" in DS.deal_status("MOD", date(2026, 12, 25))["evidence"]["consideration"]


def test_NEGATIVE_the_reviews_are_invisible_before_the_sweep():
    for sym in ("AJG", "META", "GPN"):
        assert DS.deal_status(sym, date(2026, 12, 24))["status"] == DS.NOT_CHECKED
        s = DS.deal_status(sym, date(2026, 12, 25))
        assert (s["status"], s["reviewed_on"], s["never_ready"]) == (DS.CLEAR_REVIEWED, "2026-12-25", False)


# ═══════════════════════════════════ (a) a review counts only from the row's pivot day ════════════════════════════
@pytest.mark.parametrize("pivot,counts,reason", [
    ("2026-12-20", True, None), ("2026-12-25", True, None), (date(2026, 12, 1), True, None),
    ("2026-12-26", False, DS.REVIEW_OLDER), (date(2027, 1, 4), False, DS.REVIEW_OLDER),
    (None, False, DS.NO_PIVOT_DATE), ("not a day", False, DS.NO_PIVOT_DATE),
])
def test_review_counts_on_or_after_the_pivot_day_only(pivot, counts, reason):
    d = _doc(_review("ZZZ", "2026-12-25T15:00:00Z"))
    chk = DS.deal_status("ZZZ", date(2026, 12, 26), doc=d)
    rc = DS.review_counts(chk, pivot)
    assert (rc["counts"], rc["reason"], rc["reviewed_on"]) == (counts, reason, "2026-12-25")
    assert "12-25" in rc["text"]
    got = DS.for_pivot(chk, pivot)
    assert got["status"] == (DS.CLEAR_REVIEWED if counts else DS.NOT_CHECKED)
    assert got["never_ready"] is (not counts)


def test_the_review_day_is_its_et_day_not_its_utc_day():
    """02:00 UTC on 12-26 is 21:00 ET on 12-25: a pivot set on 12-26 is newer than that review."""
    d = _doc(_review("ZZZ", "2026-12-26T02:00:00Z"))
    chk = DS.deal_status("ZZZ", date(2026, 12, 27), doc=d)
    assert chk["reviewed_on"] == "2026-12-25"
    assert DS.review_counts(chk, "2026-12-26")["counts"] is False
    assert DS.review_counts(chk, "2026-12-25")["counts"] is True


@pytest.mark.parametrize("rec", [
    {"symbol": "ZZZ", "status": DS.ACQUIRER, "role": "acquirer", "known_from": "2026-11-01T00:00:00Z", "evidence": []},
    {"symbol": "ZZZ", "status": DS.CONFIRMED_CASH, "role": "target", "type": "cash",
     "first_public_at": "2026-11-01T00:00:00Z", "status_history": [], "terms_history": [], "evidence": []},
])
def test_NEGATIVE_only_a_no_deal_review_is_dated_against_the_pivot(rec):
    chk = DS.deal_status("ZZZ", date(2026, 12, 25), doc=_doc(rec))
    assert DS.review_counts(chk, "2026-12-20")["counts"] is None
    assert DS.for_pivot(chk, "2026-12-20")["status"] == chk["status"]
    st = D.status("ZZZ", date(2026, 12, 25), doc=_doc(rec))
    assert D.for_row(st, _row(pivot_set_on="2026-12-20"))["status"] == st["status"]


def test_for_row_names_the_review_day_and_drops_the_evidence_when_it_does_not_count():
    d = _doc(_review("ZZZ", "2026-12-10T15:00:00Z"))
    st = D.status("ZZZ", date(2026, 12, 25), doc=d)
    ok = D.for_row(st, _row(pivot_set_on="2026-12-01"))
    assert (ok["status"], ok["row_text"], ok["check"]["status"]) == (D.NO_DEAL_FOUND, "no deal found as of 12-10",
                                                                     DS.CLEAR_REVIEWED)
    old = D.for_row(st, _row(pivot_set_on="2026-12-15"))
    assert (old["status"], old["evidence"], old["check"]["status"], old["check"]["evidence"]) == (
        D.NOT_CHECKED, [], DS.NOT_CHECKED, None)
    assert old["row_text"] == "deal not checked: the review of 12-10 is older than the pivot set on 12-15"
    none = D.for_row(st, _row())
    assert none["status"] == D.NOT_CHECKED and "12-10" in none["row_text"] and "no pivot date" in none["row_text"]
    assert st["status"] == D.NO_DEAL_FOUND, "the per-symbol answer is never changed"
    capped = F.cap(_row(pivot_set_on="2026-12-15"), old, "not_correction")
    assert capped["state"] == "watch" and capped["needs_deal_check"] is True
    assert old["row_text"] in capped["reasons"] and capped["deal_check"]["status"] == DS.NOT_CHECKED


@pytest.fixture(scope="module")
def entry():
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(FX, "FIXTURE_DIR", DEALS_DIR)
        metas = {s: FX.meta(s) for s in NAMES}
    scan = {"generated_at": 1798146082, "permanent_failures": [],
            "all_results": [{"symbol": s, "rs_rank": 90, "is_etf": False, "is_candidate": False, "last_close": None,
                             "trend": {"passed": 7, "pass_all": False, "checks": {}}, "stage": {"stage": 2},
                             "entry_exit": {}} for s in NAMES]}
    return BLD.build(scan_fn=lambda: scan, load_fn=lambda syms: {s: metas[s] for s in syms if s in metas},
                     deals_doc=_doc(), as_of=date(2026, 12, 24), session=date(2026, 12, 24),
                     etf_list=("SPY",), gather_fn=lambda syms: copy.deepcopy(NO_STORE))


def _served(reply, sym, rule):
    got = [r for sec in reply["sections"] for st in F.LISTED for r in sec[st] if r["symbol"] == sym
           and r["rule"] == rule]
    assert len(got) == 1
    return got[0]


def test_serve_a_review_after_the_pivot_clears_the_row_and_shows_its_date(entry):
    """CART SST-5W: pivot set 2026-11-23 on the frozen bars; a review of 12-01 counts."""
    r = BLD.serve(entry, regime="not_correction", deals_doc=_doc(_review("CART", "2026-12-01T15:00:00Z")))
    cart = _served(r, "CART", "SST-5W")
    assert cart["facts"]["pivot_set_on"] == "2026-11-23"
    assert cart["state"] == "ready" and cart["needs_deal_check"] is False
    assert cart["deal"]["row_text"] == "no deal found as of 12-01" and cart["deal"]["check"] == DS.CLEAR_REVIEWED


def test_NEGATIVE_serve_a_review_older_than_the_pivot_is_not_checked(entry):
    r = BLD.serve(entry, regime="not_correction", deals_doc=_doc(_review("CART", "2026-11-20T15:00:00Z")))
    cart = _served(r, "CART", "SST-5W")
    assert cart["state"] == "watch" and cart["state_detected"] == "ready" and cart["needs_deal_check"] is True
    assert cart["deal"]["check"] == DS.NOT_CHECKED and cart["deal"]["status"] == D.NOT_CHECKED
    assert "deal not checked: the review of 11-20 is older than the pivot set on 11-23" in cart["reasons"]
    assert r["needs_deal_check_n"] >= 1


def test_NEGATIVE_serve_a_row_with_no_pivot_date_is_not_cleared_by_a_review(entry):
    """MOD SST-PP stores no pivot date: a review cannot be dated against it."""
    r = BLD.serve(entry, regime="not_correction", deals_doc=_doc(_review("MOD", "2026-12-01T15:00:00Z")))
    mod = _served(r, "MOD", "SST-PP")
    assert not (mod.get("facts") or {}).get("pivot_set_on")
    assert mod["state"] == "watch" and mod["needs_deal_check"] is True
    assert any("12-01" in x and "no pivot date" in x for x in mod["reasons"])


def test_the_live_list_reads_the_deal_when_it_is_served_and_a_fixed_list_at_its_day(entry):
    """A list fixed to 2026-12-24 does not see the 12-25 sweep; the same entry served live does."""
    live = dict(entry, as_of_fixed=None)
    d = _doc(_review("CART", SWEPT_AT))
    assert _served(BLD.serve(entry, regime="not_correction", deals_doc=d), "CART", "SST-5W")["deal"]["check"] == \
        DS.NOT_CHECKED
    got = _served(BLD.serve(live, regime="not_correction", deals_doc=d, now=datetime(2026, 12, 25, 15, tzinfo=UTC)),
                  "CART", "SST-5W")
    assert got["deal"]["check"] == DS.CLEAR_REVIEWED and got["deal"]["row_text"] == "no deal found as of 12-25"


# ═════════════════════════════════════════════ (b) date-only strings ══════════════════════════════════════════════
def test_a_date_only_string_is_the_end_of_that_et_day():
    assert DS.as_moment("2026-12-24") == DS.as_moment(date(2026, 12, 24)) == datetime(2026, 12, 25, 4, 59, 59,
                                                                                     tzinfo=UTC)
    assert DS.as_moment(" 2026-12-24 ") == DS.as_moment(date(2026, 12, 24))
    assert DS.deal_status("MOD", "2026-12-09")["status"] == DS.PENDING_TARGET, "accepted 09:17 ET that day"
    assert DS.deal_status("MOD", "2026-12-08")["status"] == DS.NOT_CHECKED
    assert D.status("MOD", "2026-12-09")["status"] == D.CONFIRMED_CASH


@pytest.mark.parametrize("bad", ["2026-13-01", "2026-12-32", "12/24/2026", "yesterday", ""])
def test_NEGATIVE_a_bad_date_string_is_refused_never_guessed(bad):
    with pytest.raises(ValueError):
        DS.as_moment(bad)


def test_NEGATIVE_a_time_string_keeps_its_own_reading():
    assert DS.as_moment("2026-12-24T10:00:00") == datetime(2026, 12, 24, 10, tzinfo=UTC), "naive = UTC, as before"
    assert DS.as_moment("2026-12-24T10:00:00-05:00") == datetime(2026, 12, 24, 15, tzinfo=UTC)


# ════════════════════════════════════════════════ (c) the chip ════════════════════════════════════════════════════
def test_cart_gets_a_strict_card_chip_like_mod():
    chips = {r["symbol"]: r["chip"] for r in D.public(date(2026, 12, 25))["deals"]}
    assert chips["CART"] == D.CHIP_TEXT[D.MIXED] == "⚠ Pending cash-and-stock deal"
    assert chips["MOD"] == D.CHIP_TEXT[D.CONFIRMED_CASH]
    assert D.CHIP_TEXT[D.STOCK].startswith("⚠") and D.CHIP_TEXT[D.COMPLETED].startswith("⚠")


def test_NEGATIVE_no_chip_for_a_name_that_is_not_blocked():
    assert set(D.CHIP_TEXT) <= set(D.BLOCKING)
    chips = {r["symbol"]: r["chip"] for r in D.public(date(2026, 12, 25))["deals"]}
    assert all(chips[s] is None for s in CLEAR_49)
    assert "A" not in chips


# ═══════════════════════════════════════════════ (d) the validator ════════════════════════════════════════════════
def _target(status, hist, **kw):
    r = {"symbol": "ZZZ", "role": "target", "type": "cash", "status": status, "first_public_at": "2026-11-02T13:00:00Z",
         "status_history": hist, "terms_history": [], "evidence": []}
    r.update(kw)
    return r


@pytest.mark.parametrize("bad,msg", [
    (_doc(_target(DS.TERMINATED, [])), "no dated status_history"),
    (_doc(_target(DS.COMPLETED, [])), "no dated status_history"),
    (_doc(_target(DS.COMPLETED, [{"at": "2026-11-02T13:00:00Z", "status": DS.CONFIRMED_CASH}])),
     "no dated status_history"),
    (_doc(_target(DS.TERMINATED, [{"at": "not a time", "status": DS.TERMINATED}])), "no dated status_history"),
    (_doc(_target(DS.CONFIRMED_CASH, [], consideration="$10.00 cash")), "undated consideration"),
    (_doc(_target(DS.CONFIRMED_CASH, [], terms_history=[{"cash_per_share": 10.0}])), "terms_history entry"),
    (_doc(_target(DS.CONFIRMED_CASH, []), open_reads=[{"symbol": "ZZZ"}]), "open_reads"),
    (_doc(open_reads=[{"why": "no symbol"}]), "open_reads"),
])
def test_NEGATIVE_the_validator_refuses_a_record_that_would_leak_later_facts(bad, msg):
    with pytest.raises(ValueError, match=msg):
        DS.validate(bad)


def test_a_dated_end_of_deal_is_accepted_and_read_only_from_its_day():
    rec = _target(DS.TERMINATED, [{"at": "2026-11-02T13:00:00Z", "status": DS.CONFIRMED_CASH},
                                  {"at": "2026-11-20T13:00:00Z", "status": DS.TERMINATED}])
    d = DS.validate(_doc(rec))
    assert DS.deal_status("ZZZ", "2026-11-19", doc=d)["status"] == DS.PENDING_TARGET
    assert DS.deal_status("ZZZ", "2026-11-20", doc=d)["status"] == DS.TERMINATED
    DS.validate(_doc(_target(DS.CONFIRMED_CASH, []), open_reads=[{"symbol": "YYY"}]))


def test_NEGATIVE_later_terms_in_words_never_leak_into_an_earlier_as_of():
    rec = _target(DS.CONFIRMED_CASH, [{"at": "2026-11-02T13:00:00Z", "status": DS.CONFIRMED_CASH,
                                       "accession": "0000000000-26-000001"}],
                  terms_history=[{"at": "2026-11-02T13:00:00Z", "cash_per_share": 10.0,
                                  "consideration": "$10.00 in cash", "accession": "0000000000-26-000001"},
                                 {"at": "2026-11-20T13:00:00Z", "cash_per_share": 12.0,
                                  "consideration": "$12.00 in cash after a raise", "accession": "0000000000-26-000002"}],
                  evidence=[{"form": "8-K", "accession": "0000000000-26-000001", "accepted_at": "2026-11-02T13:00:00Z"}])
    d = DS.validate(_doc(rec))
    early = DS.deal_status("ZZZ", "2026-11-19", doc=d)["evidence"]["consideration"]
    late = DS.deal_status("ZZZ", "2026-11-20", doc=d)["evidence"]["consideration"]
    assert (early, late) == ("$10.00 in cash", "$12.00 in cash after a raise")
    assert DS.consideration({"consideration": "undated words", "terms_history": []}) is None


def test_the_repo_file_passes_the_new_rules():
    raw = json.loads(DS.DEALS_PATH.read_text())
    DS.validate(raw)
    assert not [r["symbol"] for r in raw["records"] if "consideration" in r]


# ══════════════════════════════════════════ (e) the rules text, (f) the cross wording ═════════════════════════════
def test_the_rules_text_says_when_the_deal_status_is_read():
    """`build.serve` reads the deal file at request time: the words say 'when the list is served' [review 2026-12-25;
    the earlier pin 'at the time the list is built (live)' named the wrong moment]."""
    notes = " ".join(R.RULES["SST-F1"]["notes"])
    assert "read when the list is served" in notes and "fixed to a past day" in notes
    assert "as of the list's day" not in notes and "at the time the list is built" not in notes
    assert "on or after the day the row's current pivot was set" in notes
    doc = (REPO / "docs" / "sepa" / "short_term_rules.md").read_text()
    assert "read when the list is served" in doc and "fixed to a past day" in doc
    assert "as of the list's day" not in doc and "at the time the list is built" not in doc


def test_the_cross_docstring_says_the_earlier_break_broke_on_or_after_the_start():
    d = inspect.getdoc(CX._later_failed)
    assert "BROKE (its first cross) on or after the winner's start" in d and "the last month's start" in d
    src = inspect.getsource(CX)
    assert "whose break failed on or after the winner's start" not in src
    assert "window whose break failed\non or after the winner's start" not in src


# ═══════════════ refix 2026-12-25: the Antonacci tab reads the file's review through the row's pivot day ═══════════
# `sepa.antonacci.candidates._row_read` used the judge's per-symbol deal status (no pivot), so a no-deal review cleared
# a row that SEPA Short Term (`deals.for_row`) holds as "deal not checked". Now both route through
# `sepa.deal_status.for_pivot`: one deal answer, one reading.
from sepa import eligibility as ELIG                                         # noqa: E402
from sepa.antonacci import candidates as CAND                                # noqa: E402

REVIEW_AT = "2026-12-25T15:00:00Z"                                           # ET day 2026-12-25
AT_REFIX = datetime(2026, 12, 25, 22, 0, tzinfo=UTC)


def _rv(sym="ABC", status=DS.NO_DEAL_FOUND, at=REVIEW_AT, **kw):
    r = {"symbol": sym, "role": "unknown" if status in DS.NOT_A_TARGET else "target", "type": None, "status": status, "known_from": at,
         "status_history": ([{"status": status, "at": at}] if status in DS.NEEDS_DATED_HISTORY else []),
         "terms_history": [], "evidence": []}
    r.update(kw)
    return r


def _judge_check(rec, sym="ABC"):
    """The judge's deal check exactly as `eligibility.judge` puts it in `checks["deal"]`."""
    return ELIG._deal(sym, AT_REFIX, DS.validate(_doc(rec)))


def _sst_row(pivot_set_on, sym="ABC"):
    return {"symbol": sym, "rule": "SST-5W", "state": F.READY, "state_uncapped": F.READY, "state_detected": F.READY,
            "needs_deal_check": False, "facts": {"pivot_set_on": pivot_set_on}, "reasons": [], "caps": [],
            "deal": {"check": DS.CLEAR_REVIEWED, "check_text": DS.TEXT[DS.CLEAR_REVIEWED]}}


@pytest.mark.parametrize("pivot,ok", [("2026-12-24", True), ("2026-12-25", True), ("2026-12-26", False),
                                      (None, False)])
def test_antonacci_row_read_dates_the_file_review_against_the_rows_pivot(pivot, ok):
    chk = _judge_check(_rv())
    assert chk["status"] == DS.CLEAR_REVIEWED and chk["file_status"] == DS.NO_DEAL_FOUND
    rd = CAND._row_read(_sst_row(pivot), "ABC", chk, [], AT_REFIX, F.REGIME_OK)
    assert rd["deal"]["ok"] is ok
    if ok:
        assert rd["deal"]["source"] == "reviewed deal file" and rd["deal"]["review"]["counts"] is True
    else:
        assert rd["deal"]["source"] is None and "12-25" in rd["deal"]["reason"]


def test_NEGATIVE_no_pivot_day_never_clears_from_the_file_on_the_antonacci_tab():
    rd = CAND._row_read(_sst_row(None), "ABC", _judge_check(_rv()), [], AT_REFIX, F.REGIME_OK)
    assert rd["deal"]["ok"] is False
    assert rd["deal"]["reason"] == DS.REVIEW_NO_PIVOT_TEXT.format(d="12-25")


def test_NEGATIVE_an_older_review_reads_not_checked_and_names_both_days():
    rd = CAND._row_read(_sst_row("2026-12-26"), "ABC", _judge_check(_rv()), [], AT_REFIX, F.REGIME_OK)
    assert rd["deal"]["ok"] is False
    assert rd["deal"]["reason"] == DS.REVIEW_OLDER_TEXT.format(d="12-25", p="12-26")


def test_NEGATIVE_no_pivot_day_and_a_dated_deal_check_still_does_not_clear():
    """deal_checks.json has the same no-pivot rule: neither source can date a review against an unknown pivot."""
    recs = CAND.validate_deal_checks({"schema": CAND.DEAL_CHECKS_SCHEMA, "records": [
        {"symbol": "ABC", "result": "no_deal_found", "checked_at": "2026-12-25T12:00:00-05:00",
         "source": "EDGAR full-text search", "reviewer": "test"}]})
    rd = CAND._row_read(_sst_row(None), "ABC", _judge_check(_rv()), recs, AT_REFIX, F.REGIME_OK)
    assert rd["deal"]["ok"] is False and rd["deal"]["reason"] == CAND.NO_PIVOT_DATE


@pytest.mark.parametrize("rec,ok", [
    (_rv(status=DS.TERMINATED), True),                                   # an ended deal is not a dated review
    (_rv(role="acquirer", status=DS.ACQUIRER), True),                    # an acquirer note is not a dated review
])
def test_non_review_file_answers_are_not_dated_against_the_pivot(rec, ok):
    rd = CAND._row_read(_sst_row(None), "ABC", _judge_check(rec), [], AT_REFIX, F.REGIME_OK)
    assert rd["deal"]["ok"] is ok and rd["deal"]["source"] == "reviewed deal file"


@pytest.mark.parametrize("status", [DS.CONFIRMED_CASH, DS.COMPLETED])
def test_NEGATIVE_a_blocking_file_answer_stays_blocking_whatever_the_pivot(status):
    rec = _rv(status=status, type="cash")
    for pivot in (None, "2026-12-01", "2026-12-30"):
        rd = CAND._row_read(_sst_row(pivot), "ABC", _judge_check(rec), [], AT_REFIX, F.REGIME_OK)
        assert rd["deal"]["ok"] is False and rd["deal"]["source"] == "reviewed deal file"


@pytest.mark.parametrize("pivot", ["2026-12-24", "2026-12-25", "2026-12-26", None])
def test_antonacci_and_short_term_give_one_reading_of_the_same_review(pivot):
    rec = _rv()
    doc = DS.validate(_doc(rec))
    row = _sst_row(pivot)
    sst = D.for_row(D.status("ABC", AT_REFIX, doc=doc), row)
    ant = CAND._row_read(row, "ABC", _judge_check(rec), [], AT_REFIX, F.REGIME_OK)
    assert ant["deal"]["ok"] is (sst["status"] != D.NOT_CHECKED)


def test_file_deal_for_row_passes_none_through_and_never_mutates_the_check():
    assert CAND.file_deal_for_row(None, "2026-12-25") is None
    assert CAND.file_deal_for_row({"status": None}, "2026-12-25") is None
    chk = _judge_check(_rv())
    before = copy.deepcopy(chk)
    out = CAND.file_deal_for_row(chk, None)
    assert out["status"] == DS.NOT_CHECKED and chk == before


# ═════════════════════════ review round 2026-12-25 (G2): record times, text look-ahead, file date, CART ══════════════
ET = DS.ET


def _et(y, m, d, hh=0, mm=0, ss=0):
    return datetime(y, m, d, hh, mm, ss, tzinfo=ET)


# ── 1) a date-only time IN the file is the end of that ET day ─────────────────────────────────────────────────────
def test_a_date_only_record_time_is_the_end_of_that_et_day():
    assert DS._when("2026-12-25") == DS._when(" 2026-12-25 ") == DS.as_moment(date(2026, 12, 25)) == \
        _et(2026, 12, 25, 23, 59, 59)
    d = DS.validate(_doc(_review("ZZZ", "2026-12-25")))
    got = DS.deal_status("ZZZ", date(2026, 12, 25), doc=d)
    assert (got["status"], got["reviewed_on"], got["never_ready"]) == (DS.CLEAR_REVIEWED, "2026-12-25", False)
    assert DS.deal_status("ZZZ", _et(2026, 12, 25, 23, 59, 59), doc=d)["status"] == DS.CLEAR_REVIEWED
    assert DS.deal_status("ZZZ", _et(2026, 12, 26, 9, 30), doc=d)["status"] == DS.CLEAR_REVIEWED


@pytest.mark.parametrize("at", [datetime(2026, 12, 25, 0, 0, 0, tzinfo=UTC),        # 19:00 ET 12-24: the old bug
                                _et(2026, 12, 24, 23, 59, 59), _et(2026, 12, 25, 9, 30), _et(2026, 12, 25, 23, 59, 58),
                                date(2026, 12, 24), "2026-12-24"])
def test_NEGATIVE_a_record_known_from_a_day_is_not_visible_before_that_day_ends(at):
    d = DS.validate(_doc(_review("ZZZ", "2026-12-25")))
    got = DS.deal_status("ZZZ", at, doc=d)
    assert (got["status"], got["reviewed_on"], got["never_ready"]) == (DS.NOT_CHECKED, None, True)
    assert D.status("ZZZ", at, doc=d)["status"] == D.NOT_CHECKED


def test_NEGATIVE_date_only_history_terms_and_evidence_are_cut_at_the_end_of_their_day():
    rec = _target(DS.TERMINATED, [{"at": "2026-11-02", "status": DS.CONFIRMED_CASH, "accession": "0000000000-26-000001"},
                                  {"at": "2026-11-20", "status": DS.TERMINATED, "accession": "0000000000-26-000002"}],
                  first_public_at="2026-11-02",
                  terms_history=[{"at": "2026-11-02", "cash_per_share": 10.0, "accession": "0000000000-26-000001"}],
                  evidence=[{"form": "8-K", "accession": "0000000000-26-000001", "accepted_at": "2026-11-02"},
                            {"form": "8-K", "accession": "0000000000-26-000002", "accepted_at": "2026-11-20"}])
    d = DS.validate(_doc(rec))
    assert DS.deal_status("ZZZ", _et(2026, 11, 2, 16), doc=d)["status"] == DS.NOT_CHECKED
    assert DS.deal_status("ZZZ", date(2026, 11, 2), doc=d)["status"] == DS.PENDING_TARGET
    mid = D.status("ZZZ", _et(2026, 11, 20, 12), doc=d)
    assert mid["status"] == D.CONFIRMED_CASH and [e["accession"] for e in mid["evidence"]] == ["0000000000-26-000001"]
    assert DS.deal_status("ZZZ", _et(2026, 11, 20, 12), doc=d)["status"] == DS.PENDING_TARGET
    assert DS.deal_status("ZZZ", date(2026, 11, 20), doc=d)["status"] == DS.TERMINATED


def test_NEGATIVE_an_unreadable_record_time_is_never_guessed():
    d = DS.validate(_doc(_review("ZZZ", "Dec 25 2026")))
    assert DS._when("Dec 25 2026") is None and DS._when("2026-12-32") is None
    assert DS.deal_status("ZZZ", date(2027, 6, 1), doc=d)["status"] == DS.NOT_CHECKED


# ── 2) free text written at the review is never served before it ───────────────────────────────────────────────
def _served_text(row) -> str:
    return json.dumps({k: row.get(k) for k in ("note", "evidence", "terms_history", "row_text")})


def test_NEGATIVE_sgry_at_10_27_serves_no_words_about_later_events():
    row = next(r for r in D.public(date(2026, 10, 27))["deals"] if r["symbol"] == "SGRY")
    assert row["note"] is None
    assert [e["accepted_at"] for e in row["evidence"]] == ["2026-10-26T13:03:42Z"], "the 8-K of 10-26 only"
    txt = _served_text(row)
    for later in ("27.75", "2026-12-24", "2026-12-23", "DEFM14A", "28.00", "25.00", "Amendment"):
        assert later not in txt, later
    assert row["cash_per_share"] == 23.5
    rec = D.status("SGRY", date(2026, 10, 27))["record"]
    assert all(rec.get(k) is None for k in DS.REVIEW_TEXT_KEYS)
    assert all(e.get(k) is None for e in rec["evidence"] for k in DS.EVIDENCE_REVIEW_KEYS)


def test_NEGATIVE_brze_at_11_01_does_not_show_the_proxy_filed_on_11_30():
    row = next(r for r in D.public(date(2026, 11, 1))["deals"] if r["symbol"] == "BRZE")
    assert row["note"] is None and "DEFM14A" not in [e["form"] for e in row["evidence"]]
    assert "2026-11-30" not in _served_text(row) and "2026-12-24" not in _served_text(row)
    ev = DS.deal_status("BRZE", date(2026, 11, 1))["evidence"]
    assert (ev["form"], ev["accession"]) == ("8-K", "0000950103-26-015850")
    assert "2026-11-30" not in json.dumps(ev)


def test_the_review_words_are_served_from_the_review_day_on():
    rows = {r["symbol"]: r for r in D.public(date(2026, 12, 24))["deals"]}
    assert "27.75 on 2026-12-24" in rows["SGRY"]["note"]
    assert all(e["read"] for e in rows["SGRY"]["evidence"]), "the read lines come back with the review"
    assert "DEFM14A" in [e["form"] for e in rows["SGRY"]["evidence"]]
    assert any("2026-11-30" in (e.get("proves") or "") for e in rows["BRZE"]["evidence"])
    late = {r["symbol"]: r for r in D.public(None)["deals"]}
    assert late["SGRY"]["note"] == rows["SGRY"]["note"]


def test_NEGATIVE_no_record_serves_undated_text_one_second_before_its_review(recs):
    n = 0
    for sym, rec in recs.items():
        tf = DS.text_from(rec)
        kf = DS.known_from(rec)
        assert tf is not None, sym
        if tf <= kf:
            continue                                     # the record itself is the review: no earlier read exists
        before = D.status(sym, tf - timedelta(seconds=1))
        assert before["status"] != D.NOT_CHECKED, sym     # control: the deal itself is visible
        assert before["record"]["note"] is None, sym
        assert all(e.get("accepted_at") for e in before["evidence"]), sym
        at = D.status(sym, tf)
        assert at["record"]["note"] == rec.get("note"), sym
        assert len(at["evidence"]) >= len(before["evidence"]), sym
        n += 1
    assert n >= 6, "BRZE BMBL SGRY MOD CART QGEN have a filing before their review"


def test_text_from_is_the_review_moment():
    assert DS.text_from(_review("ZZZ", SWEPT_AT)) == DS._when(SWEPT_AT), "a review record: its own moment"
    t = _target(DS.CONFIRMED_CASH, [], reviewed_at="2026-12-24", note="x")
    assert DS.text_from(t) == _et(2026, 12, 24, 23, 59, 59)
    bare = _target(DS.CONFIRMED_CASH, [], note="written some day", evidence=[{"form": "DEFM14A", "proves": "later"}])
    assert DS.text_from(bare) is None
    cut = DS.cut(bare, datetime(2030, 1, 1, tzinfo=UTC))
    assert cut["note"] is None and cut["evidence"] == [], "NEGATIVE: undated text with no review date is never served"


# ── 4) the file's own date = the newest review ─────────────────────────────────────────────────────────────────
def test_the_file_reviewed_at_is_its_newest_review(recs):
    doc = DS.load()
    newest = max(DS._when(r["reviewed_at"]) for r in recs.values() if r.get("reviewed_at"))
    assert doc["reviewed_at"] == "2026-12-25" and DS._when(doc["reviewed_at"]) == newest
    assert D.public(None)["reviewed_at"] == "2026-12-25"


# ── 5) CART: the sweep saw the 425 first; the record keeps the earlier 8-K ──────────────────────────────────────
def test_cart_note_names_the_sweeps_first_filing_and_keeps_the_earlier_8k(recs):
    r = recs["CART"]
    assert "DoorDash 425 at 07:28:55 ET" in r["note"] and "0001792789-26-000062 at 07:21 ET" in r["note"]
    ev = {e["form"]: e for e in r["evidence"]}
    assert DS._when(ev["425"]["accepted_at"]).astimezone(ET).strftime("%H:%M:%S") == "07:28:55"
    assert DS._when(r["first_public_at"]).astimezone(ET).strftime("%H:%M") == "07:21"
    assert r["status_history"][0]["accession"] == "0001792789-26-000062"


def test_NEGATIVE_cart_still_counts_from_the_earlier_8k_not_the_425():
    assert DS.deal_status("CART", datetime(2026, 10, 29, 11, 21, 0, tzinfo=UTC))["status"] == DS.PENDING_TARGET
    assert DS.deal_status("CART", datetime(2026, 10, 29, 11, 20, 59, tzinfo=UTC))["status"] == DS.NOT_CHECKED
    early = D.status("CART", datetime(2026, 10, 29, 11, 25, tzinfo=UTC))
    assert early["record"]["note"] is None, "the 12-25 note is not served on 10-29"
    assert [e["form"] for e in early["evidence"]] == ["8-K"]
