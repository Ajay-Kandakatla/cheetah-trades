"""`sepa.deal_status` — the deal status of one name AS OF one moment [his answer 4, 2026-12-24].

His words: "Deal filter needs as-of evidence and pending target classification across SST, DM and Antonacci,
independent of price pinning. Skip-the-month is not a fix for outstanding mergers."

Pinned here: the three SEC-verified events (MOD, CART, BMBL) in the reviewed file match the research fixture; the as-of
boundary (a filing accepted later is invisible, one day before acceptance is not known); the mixed CART deal is a
pending MIXED target; the classification of every file status; the module imports neither SEPA Short Term nor the
scanner, reads no price, writes nothing. NEGATIVE cases are mandatory (Rule #6).
"""
from __future__ import annotations

import json
import socket
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from sepa import deal_status as DS

BACKEND = Path(__file__).resolve().parents[1]
FIX = Path(__file__).resolve().parent / "fixtures" / "deals"
EVENTS = json.loads((FIX / "events_2026_12_24.json").read_text())["events"]
EV = {e["symbol"]: e for e in EVENTS}
UTC = timezone.utc
MOD_AT = datetime(2026, 12, 9, 14, 17, 0, tzinfo=UTC)
CART_AT = datetime(2026, 10, 29, 11, 21, 0, tzinfo=UTC)
BMBL_AT = datetime(2026, 10, 13, 12, 56, 0, tzinfo=UTC)


def _doc(*records):
    return {"schema": DS.SCHEMA, "reviewed_at": "2026-12-24", "records": list(records)}


def _rec(sym="ZZZ", status=DS.CONFIRMED_CASH, at="2026-11-02T13:00:00Z", **kw):
    r = {"symbol": sym, "role": "target", "type": "cash", "first_public_at": at, "status": status,
         "status_history": [{"at": at, "status": status, "accession": "0000000000-26-000001"}],
         "terms_history": [{"at": at, "cash_per_share": 10.0, "extra": None, "accession": "0000000000-26-000001"}],
         "evidence": [{"form": "8-K", "accession": "0000000000-26-000001", "url": "https://www.sec.gov/x",
                       "accepted_at": at}]}
    r.update(kw)
    return r


# ═════════════════════════════════════ the three verified events, as of 2026-12-24 ═══════════════════════════════════
@pytest.mark.parametrize("sym,kind,acc,et", [
    ("MOD", "cash", "0001104659-26-135799", "2026-12-09T09:17:00-05:00"),
    ("CART", "mixed", "0001792789-26-000062", "2026-10-29T07:21:00-04:00"),
    ("BMBL", "cash", "0000950103-26-015480", "2026-10-13T08:56:00-04:00"),
])
def test_the_verified_deals_are_pending_targets_with_their_filing(sym, kind, acc, et):
    s = DS.deal_status(sym, date(2026, 12, 24))
    assert (s["status"], s["kind"], s["never_ready"]) == (DS.PENDING_TARGET, kind, True)
    ev = s["evidence"]
    assert (ev["accession"], ev["accepted_at"], ev["form"]) == (acc, et, "8-K")
    assert ev["accepted_at_utc"] == EV[sym]["earliest_sec_accepted_at"]
    assert ev["url"].startswith("https://www.sec.gov/Archives/edgar/data/")
    assert ev["consideration"]


def test_cart_is_a_mixed_deal_not_a_cash_deal():
    s = DS.deal_status("CART", date(2026, 12, 24))
    assert s["kind"] == "mixed" and s["file_status"] == DS.MIXED and s["text"] == DS.KIND_TEXT["mixed"]
    assert "0.3372 DoorDash share" in s["evidence"]["consideration"] and "$65.00" in s["evidence"]["consideration"]
    assert s["acquirer"] == "DoorDash, Inc."


def test_the_reviewed_file_matches_the_research_fixture():
    recs = DS.records(DS.load())
    for sym in ("MOD", "CART", "BMBL"):
        r, e = recs[sym], EV[sym]
        assert r["first_public_at"] == e["earliest_sec_accepted_at"]
        assert r["status_history"][0]["accession"] == e["earliest_sec_filing"]
        assert r["agreement_date"] == e["signed"]
        accs = {f["accession"]: f["accepted_at"] for f in e["filings"]}
        for x in r["evidence"]:
            if x.get("accepted_at") and x["accession"] in accs:
                assert x["accepted_at"] == accs[x["accession"]], (sym, x["accession"])
    assert recs["MOD"]["cash_per_share"] == 267.35 and recs["BMBL"]["cash_per_share"] == 6.05
    assert recs["CART"]["type"] == recs["CART"]["status"] == DS.MIXED


def test_NEGATIVE_unverified_secondary_items_stay_out_of_the_reviewed_file():
    unv = json.loads((FIX / "events_2026_12_24.json").read_text())["unverified"]
    assert {u["symbol"] for u in unv} == {"MOD", "CART"}
    text = DS.DEALS_PATH.read_text()
    for needle in ("17:56", "Bloomberg", "Finviz", "24/7 Wall"):
        assert needle not in text, needle


# ═════════════════════════════════════════════════ the as-of boundary ════════════════════════════════════════════════
@pytest.mark.parametrize("sym,at", [("MOD", MOD_AT), ("CART", CART_AT), ("BMBL", BMBL_AT)])
def test_NEGATIVE_one_second_before_acceptance_is_not_known(sym, at):
    assert DS.deal_status(sym, at - timedelta(seconds=1))["status"] == DS.NOT_CHECKED
    assert DS.deal_status(sym, at)["status"] == DS.PENDING_TARGET


@pytest.mark.parametrize("sym,day_before,day_of", [("MOD", date(2026, 12, 8), date(2026, 12, 9)),
                                                   ("CART", date(2026, 10, 28), date(2026, 10, 29)),
                                                   ("BMBL", date(2026, 10, 12), date(2026, 10, 13))])
def test_NEGATIVE_the_list_of_the_day_before_acceptance_does_not_know_the_deal(sym, day_before, day_of):
    before = DS.deal_status(sym, day_before)
    assert (before["status"], before["kind"], before["evidence"], before["never_ready"]) == (
        DS.NOT_CHECKED, None, None, True)
    assert DS.deal_status(sym, day_of)["status"] == DS.PENDING_TARGET


def test_NEGATIVE_a_filing_accepted_later_is_invisible():
    """MOD at 14:17:30 UTC: the 8-K (14:17:00) counts, the DEFA14A (14:18:31) is not public yet."""
    rec = DS.records(DS.load())["MOD"]
    cut = DS.cut(rec, datetime(2026, 12, 9, 14, 17, 30, tzinfo=UTC))
    assert [e["form"] for e in cut["evidence"]] == ["8-K"]
    assert [e["form"] for e in DS.cut(rec, datetime(2026, 12, 9, 14, 18, 31, tzinfo=UTC))["evidence"]] == ["8-K",
                                                                                                          "DEFA14A"]
    later = _rec(status_history=[{"at": "2026-11-02T13:00:00Z", "status": DS.CONFIRMED_CASH},
                                 {"at": "2026-11-20T13:00:00Z", "status": DS.TERMINATED}])
    d = _doc(later)
    assert DS.deal_status("ZZZ", date(2026, 11, 19), doc=d)["status"] == DS.PENDING_TARGET
    assert DS.deal_status("ZZZ", date(2026, 11, 20), doc=d)["status"] == DS.TERMINATED


def test_no_expiry_and_no_window_skip_the_month_is_no_fix():
    """[his answer 4] The record decides, not a momentum window: still pending months later (no date is invented)."""
    for at in (date(2027, 1, 12), date(2027, 6, 30)):
        assert DS.deal_status("MOD", at)["status"] == DS.PENDING_TARGET


# ═══════════════════════════════════════════════ classification ══════════════════════════════════════════════════════
@pytest.mark.parametrize("fs,role,rtype,want", [
    (DS.CONFIRMED_CASH, "target", "cash", (DS.PENDING_TARGET, "cash")),
    (DS.CONTESTED, "target", "cash", (DS.PENDING_TARGET, "cash")),
    (DS.SUSPECT, "unknown", "unknown", (DS.PENDING_TARGET, None)),
    (DS.STOCK, "target", "stock", (DS.PENDING_TARGET, "stock")),
    (DS.MIXED, "target", "mixed", (DS.PENDING_TARGET, "mixed")),
    (DS.COMPLETED, "target", "cash", (DS.COMPLETED, "cash")),
    (DS.TERMINATED, "target", "stock", (DS.TERMINATED, "stock")),
    (DS.NO_DEAL_FOUND, "unknown", None, (DS.CLEAR_REVIEWED, None)),
    (DS.ACQUIRER, "acquirer", "stock", (DS.CLEAR_REVIEWED, None)),
    (DS.STOCK, "acquirer", "stock", (DS.CLEAR_REVIEWED, None)),
    (None, None, None, (DS.NOT_CHECKED, None)),
    ("pending_maybe", "target", "cash", (DS.NOT_CHECKED, None)),
])
def test_every_file_status_maps_to_one_answer(fs, role, rtype, want):
    assert DS.classify(fs, role, rtype) == want


def test_NEGATIVE_only_a_review_or_a_terminated_or_acquirer_record_may_be_ready():
    assert set(DS.NEVER_READY) == {DS.PENDING_TARGET, DS.COMPLETED, DS.NOT_CHECKED}
    assert DS.CLEAR_REVIEWED not in DS.NEVER_READY and DS.TERMINATED not in DS.NEVER_READY


def test_a_dated_no_deal_review_counts_only_from_its_review_moment():
    d = _doc({"symbol": "ZZZ", "status": DS.NO_DEAL_FOUND, "role": "unknown", "known_from": "2026-12-20T00:00:00Z",
              "evidence": []})
    assert DS.deal_status("ZZZ", datetime(2026, 12, 19, 23, 59, tzinfo=UTC), doc=d)["status"] == DS.NOT_CHECKED
    s = DS.deal_status("ZZZ", date(2026, 12, 24), doc=d)
    assert (s["status"], s["never_ready"], s["evidence"]) == (DS.CLEAR_REVIEWED, False, None)


def test_a_suspect_counts_from_its_review_day_with_its_undated_evidence():
    s = DS.deal_status("LIND", date(2026, 12, 24))
    assert (s["status"], s["kind"], s["evidence"]["accepted_at"]) == (DS.PENDING_TARGET, None, None)
    assert DS.deal_status("LIND", datetime(2026, 12, 23, 23, 59, 59, tzinfo=UTC))["status"] == DS.NOT_CHECKED
    assert DS.deal_status("LIND", datetime(2026, 12, 24, 0, 0, 0, tzinfo=UTC))["status"] == DS.PENDING_TARGET


def test_NEGATIVE_independent_of_price_a_contested_cash_deal_is_still_a_pending_cash_target():
    s = DS.deal_status("SGRY", date(2026, 12, 24))
    assert (s["status"], s["kind"], s["file_status"]) == (DS.PENDING_TARGET, "cash", DS.CONTESTED)
    from sepa.short_term import deals as D
    under = D.status("BRZE", date(2026, 12, 24), last=40.0)
    over = D.status("BRZE", date(2026, 12, 24), last=99.0)
    assert (under["status"], over["status"]) == (D.CONFIRMED_CASH, D.CONTESTED), "the price read is a separate tag"
    assert under["check"] == over["check"] and under["check"]["status"] == DS.PENDING_TARGET


def test_a_name_not_on_file_is_not_checked_never_clean():
    s = DS.deal_status("ZZZZ", date(2026, 12, 24))
    assert (s["status"], s["text"], s["never_ready"]) == (DS.NOT_CHECKED, "deal not checked", True)


# ═══════════════════════════════════════════════ the file guard ══════════════════════════════════════════════════════
@pytest.mark.parametrize("bad,msg", [
    ({"schema": "other", "records": []}, "schema"),
    (_doc(_rec(status="maybe")), "unknown status"),
    (_doc(_rec(), _rec()), "duplicate"),
    (_doc({**_rec(), "first_public_at": None}), "no look-ahead"),
    (_doc(_rec(status_history=[{"status": DS.MIXED}])), "status_history"),
])
def test_NEGATIVE_the_validator_refuses_a_file_it_could_misread(bad, msg):
    with pytest.raises(ValueError, match=msg):
        DS.validate(bad)


def test_the_short_term_deals_module_uses_this_one_reader():
    from sepa.short_term import deals as D
    assert D.load is DS.load and D._validate is DS.validate and D.as_moment is DS.as_moment
    assert D.FILE_STATUSES == DS.FILE_STATUSES
    assert D.MIXED in D.BLOCKING and D.STOCK in D.BLOCKING and D.MIXED not in D.NOTE_ONLY


# ═══════════════════════════════════════════ pure: no import, no fetch, no write ═════════════════════════════════════
def test_NEGATIVE_importing_it_loads_no_short_term_and_no_scanner():
    code = ("import sys; import sepa.deal_status as m; m.deal_status('MOD', '2026-12-24T23:00:00Z'); "
            "bad = [k for k in sys.modules if k.startswith('sepa.short_term') or k == 'sepa.scanner' "
            "or k.startswith('pymongo') or k.startswith('requests')]; print(bad)")
    out = subprocess.run([sys.executable, "-c", code], cwd=str(BACKEND), capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "[]"


def test_NEGATIVE_it_reads_no_price_and_writes_nothing(monkeypatch):
    src = (BACKEND / "sepa" / "deal_status.py").read_text()
    for bad in ("import requests", "pymongo", "write_text", "open(", "price_cache", "sepa.short_term import",
                "from sepa import scanner", "last_close"):
        assert bad not in src, bad

    def boom(*a, **k):
        raise AssertionError("no network")

    monkeypatch.setattr(socket, "socket", boom)
    assert DS.deal_status("CART", date(2026, 12, 24))["status"] == DS.PENDING_TARGET
