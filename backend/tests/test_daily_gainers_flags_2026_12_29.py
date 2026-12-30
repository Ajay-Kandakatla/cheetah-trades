"""Daily Gainers: exchange, leverage, split and deal flags. Unknown is said, never read as "no"."""
from __future__ import annotations

import pytest

from daily_gainers import constants as C
from daily_gainers import flags as FL
from daily_gainers.sources import BuildFailed
from tests._daily_gainers_fakes import (NIGHT, P, S, Db, basis_doc, levered_doc, market, no_net, split)  # noqa: F401

INDEX = {"BBBB": {"etf": "BBBB", "underlying": "AAAA", "factor": 2.0, "direction": "long"},
         "SSSS": {"etf": "SSSS", "underlying": "AAAA", "factor": 1.5, "direction": "short"}}


@pytest.mark.parametrize("exchange, want", [("OTC Link", "yes"), ("XNAS", "no"), ("BATS", "no"), (None, "unknown"),
                                            ("", "unknown"), ("PINK?", "unknown")])
def test_otc_flag(exchange, want):
    assert FL.otc_flag(exchange) == want
    assert FL.otc_flag(exchange, whole_market=True) == "no"


def test_load_exchanges_reads_only_named_ones():
    db = Db({"promo_universe_adds": [{"_id": "AAAA", "exchange": "XNAS"}, {"_id": "BBBB", "exchange": ""}, {"_id": "CCCC"}]})
    assert FL.load_exchanges(db) == {"AAAA": "XNAS"} and db.reads == ["promo_universe_adds"]


# ── leverage ─────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("sym, info, ref, want", [
    ("BBBB", None, None, ("yes", "2x long AAAA")), ("SSSS", None, "CS", ("yes", "1.5x short AAAA")),
    ("FFFF", {"is_etf": True, "category": "Trading--Leveraged Equity"}, "ETF", ("yes", FL.FUND_TEXT)),
    ("FFFF", {"is_etf": True, "category": "Trading--Inverse Equity"}, None, ("yes", FL.FUND_TEXT)),
    ("FFFF", {"is_etf": True, "category": "Large Blend"}, "ETF", ("no", None)),
    ("AAAA", {"is_etf": False}, None, ("no", None)), ("AAAA", None, "CS", ("no", None)), ("AAAA", None, "ADRC", ("no", None)),
    ("FFFF", {"is_etf": True, "category": None}, "ETF", ("unknown", None)),
    ("FFFF", {"is_etf": True, "category": "Trading--Miscellaneous"}, "ETF", ("unknown", None)),
    ("AAAA", None, "WARRANT", ("unknown", None)), ("AAAA", None, None, ("unknown", None)),
])
def test_levered_flag(sym, info, ref, want):
    got = FL.levered_flag(sym, etf_index=INDEX, etf_info=info, ref_type=ref)
    assert (got["state"], got["text"]) == want


def test_without_a_ready_map_no_name_is_called_unlevered():
    assert FL.levered_flag("AAAA", etf_index=None, etf_info={"is_etf": False}, ref_type="CS")["state"] == "unknown"
    fund = {"is_etf": True, "category": "Trading--Leveraged Equity"}
    assert FL.levered_flag("FFFF", etf_index=None, etf_info=fund, ref_type=None)["state"] == "yes"


@pytest.mark.parametrize("docs, state", [([levered_doc()], "ready"), ([], "missing"), ([levered_doc("2026-11-01")], "stale")])
def test_the_map_states(docs, state):
    m = FL.load_levered(Db({"levered_etf_map": docs}), NIGHT)
    assert m["state"] == state and (FL.etf_index(m) is not None) is (state == "ready")
    if state == "ready":
        assert FL.etf_index(m)["BBBB"]["underlying"] == "AAAA"


def test_NEGATIVE_a_map_in_error_fails_the_build_and_starts_no_refresh():
    db = Db()
    db.fail.add("levered_etf_map")
    with pytest.raises(BuildFailed, match="read:levered_etf_map"):
        FL.load_levered(db, NIGHT)
    assert db.writes == [] and db.reads == ["levered_etf_map"]


# ── splits ───────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("kw, state, on", [
    ({}, "none_in_window", "2026-12-29"),
    ({"since": "2026-12-28"}, "none_in_window", "2026-12-29"),
    ({"since": "2026-12-29"}, "unknown", "2026-12-29"),                                    # does not reach back
    ({"since": None}, "unknown", "2026-12-29"),
    ({"read_at": "2026-12-30T01:00:00Z"}, "none_in_window", "2026-12-29"),                 # 20:00 ET
    ({"read_at": "2026-12-29T03:00:00Z"}, "unknown", "2026-12-28"),                        # 22:00 ET the day before
    ({"status": "failed"}, "unknown", None), ({"read_at": None}, "unknown", None), ({"read_at": "junk"}, "unknown", None),
    ({"rows": [split("junk", 1, 2)]}, "unknown", "2026-12-29"),                            # an undated row proves nothing
    ({"rows": [split("2026-12-29", 9, 1)]}, "in_window", "2026-12-29"),
    ({"rows": [split("2026-12-29", 1, 4)]}, "in_window", "2026-12-29"),
    ({"rows": [split("2026-12-29", 9, 1)], "status": "failed"}, "in_window", None),        # a known split counts anyway
    ({"rows": [split("2026-12-28", 9, 1)]}, "none_in_window", "2026-12-29"),               # on prev: both closes after it
    ({"rows": [split("2026-12-30", 9, 1)]}, "none_in_window", "2026-12-29"),               # not yet
])
def test_split_flag(kw, state, on):
    got = FL.split_flag(basis_doc("AAAA", **kw), S, P)
    assert (got["state"], got["checked_on"]) == (state, on)


@pytest.mark.parametrize("doc", [None, {}, {"splits": None}, {"splits": "x"}, {"splits": {"status": "ok", "rows": None}}])
def test_NEGATIVE_no_split_record_is_unknown(doc):
    assert FL.split_flag(doc, S, P) == {"state": "unknown", "checked_on": None, "last_split": None}


def test_the_last_split_and_its_words():
    rows = [split("2026-11-19", 10, 1), split("2026-08-03", 1, 4), split("2027-01-05", 5, 1)]
    got = FL.split_flag(basis_doc("AAAA", rows=rows), S, P)["last_split"]
    assert got == {"execution_date": "2026-11-19", "split_from": 10, "split_to": 1}
    assert FL.split_words(got) == "Reverse split 1-for-10 on 11-19"
    assert FL.split_words(split("2026-11-19", 1.0, 4.0)) == "Split 4-for-1 on 11-19"
    assert FL.split_flag(basis_doc("AAAA", rows=[split("2026-11-19", "x", 1)]), S, P)["last_split"] is None


# ── chips ────────────────────────────────────────────────────────────────────────────────────────────────────────
def flags(otc="no", lev=("no", None), state="none_in_window", on="2026-12-29", last=None, deal="not_checked"):
    return {"otc": otc, "levered": {"state": lev[0], "text": lev[1]}, "split": {"state": state, "checked_on": on, "last_split": last},
            "deal": {"status": deal, "text": "deal pending"}, "instrument": "CS"}


def test_a_clean_name_has_no_chip():
    assert FL.chips(flags()) == []


def test_every_chip_in_its_order():
    got = FL.chips(flags("unknown", ("yes", "2x long AAAA"), "unknown", "2026-12-24", split("2026-11-19", 10, 1), "pending_target"))
    assert [(c["key"], c["text"], c["tone"]) for c in got] == [
        ("exchange", C.CHIP_EXCHANGE, "warn"), ("split", C.CHIP_SPLIT, "warn"), ("levered", "Leveraged: 2x long AAAA", "warn"),
        ("deal", "deal pending", "warn"), ("last_split", "Reverse split 1-for-10 on 11-19", "muted")]
    assert got[1]["title"] == "Last split check on file: 12-24"


def test_leverage_and_deal_words():
    text = lambda **k: [c["text"] for c in FL.chips(flags(**k))]  # noqa: E731
    assert text(lev=("yes", FL.FUND_TEXT)) == ["Leveraged or inverse fund"]
    assert text(lev=("unknown", None)) == ["Leverage unknown"]
    assert text(deal="completed") == ["deal pending"] and text(deal="terminated") == [] == text(deal="clear_reviewed")
    assert FL.chips(flags(state="unknown", on=None))[0]["title"] is None


def test_adjusted_closes_are_claimed_only_for_the_whole_market_source():
    f = flags(state="in_window", last=split("2026-12-29", 9, 1))
    assert [c["key"] for c in FL.chips(f)] == ["last_split"]
    assert [c["key"] for c in FL.chips(f, adjusted_proven=True)] == ["split_window", "last_split"]


# ── the reads together ───────────────────────────────────────────────────────────────────────────────────────────
def meta(db, syms=("AAAA", "BBBB", "CCCC")):
    return FL.load_meta(syms, S, P, NIGHT, db, FL.load_exchanges(db))


def test_load_meta():
    got = meta(Db(market()))
    assert got["AAAA"] == {"otc": "no", "levered": {"state": "no", "text": None}, "instrument": "CS",
                           "split": {"state": "none_in_window", "checked_on": "2026-12-29", "last_split": None},
                           "deal": {"status": "not_checked", "text": "deal not checked"}}
    assert got["BBBB"]["levered"] == {"state": "yes", "text": "2x long AAAA"} and got["CCCC"]["otc"] == "unknown"


def test_a_name_with_nothing_on_file_is_unknown_everywhere():
    f = meta(Db({"levered_etf_map": [levered_doc()]}), ["QQQQ"])["QQQQ"]
    assert (f["otc"], f["levered"]["state"], f["split"]["state"], f["instrument"]) == ("unknown", "unknown", "unknown", None)


def test_a_dotted_class_share_finds_what_is_filed_under_the_dash():
    db = Db({"levered_etf_map": [levered_doc()], "si_share_basis": [basis_doc("MM-A")],
             "promo_universe_adds": [{"_id": "MM-A", "exchange": "OTC Link"}]})
    f = meta(db, ["MM.A", "MM.B"])
    assert (f["MM.A"]["otc"], f["MM.A"]["split"]["state"], f["MM.A"]["instrument"]) == ("yes", "none_in_window", "CS")
    assert (f["MM.B"]["otc"], f["MM.B"]["split"]["state"], f["MM.B"]["instrument"]) == ("unknown", "unknown", None)


@pytest.mark.parametrize("coll", ["si_share_basis", "etf_info_cache", "levered_etf_map", "promo_universe_adds"])
def test_NEGATIVE_a_read_fault_is_never_unknown(coll):
    db = Db(market())
    db.fail.add(coll)
    with pytest.raises(BuildFailed, match=f"read:{coll}"):
        meta(db)


def test_NEGATIVE_an_unreadable_deals_file_fails_the_build(monkeypatch):
    from sepa import deal_status

    def broken(*a, **k):
        raise ValueError("deals file")
    monkeypatch.setattr(deal_status, "load", broken)
    with pytest.raises(BuildFailed, match="read:deals"):
        meta(Db(market()))
