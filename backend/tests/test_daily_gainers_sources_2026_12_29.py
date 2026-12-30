"""Daily Gainers: the reads. What is shown to be from after the close, what is not, and faults that are never "nothing"."""
from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

from daily_gainers import constants as C
from daily_gainers import session as SS
from daily_gainers import sources as SRC
from tests._daily_gainers_fakes import (AAAA, ET, GOOD_AT, NIGHT, NOON_AT, P, P_ISO, S, S_ISO, Db, aaaa_doc, bar, frame,  # noqa: F401
                                        grouped_http, market, next_day, no_net, price_doc)

EDGE = SS.closed_at(S).timestamp()


@pytest.mark.parametrize("last, cached_at, want", [
    (S, EDGE, C.CLOSED), (S, GOOD_AT, C.CLOSED), (S, EDGE - 1, C.BEFORE_CLOSE), (S, NOON_AT, C.BEFORE_CLOSE),
    (date(2026, 12, 30), GOOD_AT + 86400, C.UNCONFIRMED), (S, 0, C.BAD), (S, None, C.BAD), (S, float("nan"), C.BAD),
    (S, True, C.BAD), (S, "x", C.BAD),
])
def test_bar_state(last, cached_at, want):
    assert SRC.bar_state(last, cached_at, S) == want


def test_a_half_day_closes_at_13():
    d = date(2026, 12, 24)
    assert SRC.bar_state(d, datetime(2026, 12, 24, 13, 0, 30, tzinfo=ET).timestamp(), d) == C.CLOSED
    assert SRC.bar_state(d, datetime(2026, 12, 24, 13, 0, 29, tzinfo=ET).timestamp(), d) == C.BEFORE_CLOSE


@pytest.mark.parametrize("cached_at", [GOOD_AT, EDGE, EDGE - 1, NOON_AT, 0, None])
def test_the_state_agrees_with_the_house_rule(cached_at):
    from mcp_rs import bars_ro
    sp = bars_ro.closed_split(frame(AAAA), cached_at)
    house = C.BAD if sp["closed"] is None else C.BEFORE_CLOSE if sp["partial"] else C.CLOSED
    assert SRC.bar_state(S, cached_at, S) == house


@pytest.mark.parametrize("hour", [0, 2, 4, 5])
def test_a_stamp_is_read_as_its_own_day(hour):
    d = {"symbol": "AAAA", "cached_at": GOOD_AT, "bars": [bar(P, 4, 4, 4, 4, 1, hour), bar(S, 6, 6, 6, 6, 1, hour)]}
    (q,), cov, no_bar = SRC.quotes_of([d], S, P)
    assert (q["close"], q["prev_close"], q["bar_state"]) == (6.0, 4.0, C.CLOSED)
    assert q["bar_as_of"] == "2026-12-29T16:30:12-05:00" and no_bar == []


def test_coverage_counts_and_malformed_records():
    docs = [aaaa_doc(), price_doc("NOON", 2, 1, cached_at=NOON_AT), price_doc("ZERO", 2, 1, cached_at=0),
            price_doc("GONE", 2, 1, last=P), price_doc("OLDX", 2, 1, last=date(2026, 12, 1)), price_doc("NEWX", 2, 1, n=1),
            {"symbol": "JUNK", "cached_at": GOOD_AT, "bars": ["x"]}, {"symbol": "NONE", "cached_at": GOOD_AT, "bars": None},
            {"symbol": "NODT", "cached_at": GOOD_AT, "bars": [{"close": 1}]}, {"cached_at": 1, "bars": []}]
    quotes, cov, no_bar = SRC.quotes_of(docs, S, P)
    assert cov == {"stored": 10, "both": 3, "closed": 1, "not_confirmed": 2, "no_session_bar": 1, "no_prev": 1, "bad": 4}
    assert {q["symbol"]: q["bar_state"] for q in quotes} == {"AAAA": C.CLOSED, "NOON": C.BEFORE_CLOSE, "ZERO": C.BAD}
    assert next(q for q in quotes if q["symbol"] == "ZERO")["bar_as_of"] is None
    assert [(n["symbol"], n["last_day"]) for n in no_bar] == [("GONE", P_ISO), ("OLDX", "2026-12-01")]


def test_after_the_next_sessions_patch_nothing_can_be_dated():
    db = Db(market())
    next_day(db)
    quotes, cov, _ = SRC.read_price_cache(db, S, P)
    assert cov["closed"] == 0 and cov["both"] == 4
    assert {q["bar_state"] for q in quotes} == {C.UNCONFIRMED} and {q["bar_as_of"] for q in quotes} == {None}


def test_a_reused_ticker_has_no_previous_close(monkeypatch):
    from sepa import symbols
    assert SRC.quotes_of([aaaa_doc()], S, P)[1]["both"] == 1
    monkeypatch.setitem(symbols.FIRST_SESSION, "AAAA", (S_ISO, "made up"))
    quotes, cov, no_bar = SRC.quotes_of([aaaa_doc()], S, P)
    assert quotes == [] and cov["no_prev"] == 1 and no_bar == []


def test_a_renamed_ticker_is_cut_only_at_a_jump(monkeypatch):
    from sepa import symbols
    monkeypatch.setattr(symbols, "rename_effective", lambda s: S_ISO)
    assert SRC.quotes_of([price_doc("AAAA", 5.0, 4.9)], S, P)[1]["both"] == 1
    other = price_doc("AAAA", 90.0, 4.0)
    other["bars"][-1]["open"] = 88.0
    assert SRC.quotes_of([other], S, P)[1] == {"stored": 1, "both": 0, "closed": 0, "not_confirmed": 0, "no_session_bar": 0,
                                               "no_prev": 1, "bad": 0}


def test_the_tail_read_is_one_find_of_the_patchers_length():
    from sepa import prices
    db = Db(market())
    SRC.read_price_cache(db, S, P)
    assert db.reads == ["price_cache"]
    doc = db["price_cache"].find({}, {"bars": {"$slice": -prices._PATCH_TAIL_BARS}})[0]
    assert len(doc["bars"]) == prices._PATCH_TAIL_BARS


# ── the whole market ─────────────────────────────────────────────────────────────────────────────────────────────
def test_grouped_is_refused_while_the_switch_is_off():
    http = grouped_http({})
    with pytest.raises(SRC.BuildFailed, match="grouped_off"):
        SRC.read_grouped(S, P, NIGHT, http=http, key="k")
    assert http.calls == [] and C.GROUPED_ON is False


def test_grouped_reads_both_days_and_is_final(monkeypatch):
    monkeypatch.setattr(C, "GROUPED_ON", True)
    http = grouped_http({S_ISO: {"AAAA": (6.0, 2e6), "AA.B": (3.0, 9e6), "NEWX": (9.0, 1e6)},
                         P_ISO: {"AAAA": (4.0, 1e6), "AA.B": (2.0, 1e6), "GONE": (1.0, 1e6)}})
    quotes, cov, no_bar = SRC.read_grouped(S, P, NIGHT, http=http, key="k")
    assert http.calls == [S_ISO, P_ISO] and no_bar == []
    assert {(q["symbol"], q["close"], q["prev_close"], q["bar_state"], q["bar_as_of"]) for q in quotes} == {
        ("AAAA", 6.0, 4.0, C.FINAL, None), ("AA-B", 3.0, 2.0, C.FINAL, None)}                     # the house spelling
    assert (cov["stored"], cov["both"], cov["closed"], cov["no_session_bar"], cov["no_prev"]) == (4, 2, 2, 1, 1)


@pytest.mark.parametrize("dead", [S_ISO, P_ISO])
def test_NEGATIVE_one_failed_grouped_day_fails_the_build(monkeypatch, dead):
    monkeypatch.setattr(C, "GROUPED_ON", True)
    days = {S_ISO: {"AAAA": (6.0, 2e6)}, P_ISO: {"AAAA": (4.0, 1e6)}, dead: None}
    with pytest.raises(SRC.BuildFailed, match="read:grouped_daily"):
        SRC.read_grouped(S, P, NIGHT, http=grouped_http(days), key="k")


def test_NEGATIVE_grouped_before_the_after_hours_close(monkeypatch):
    monkeypatch.setattr(C, "GROUPED_ON", True)
    http = grouped_http({})
    with pytest.raises(SRC.BuildFailed, match="grouped_too_early"):
        SRC.read_grouped(S, P, SS.build_from(S) - timedelta(seconds=1), http=http, key="k")
    assert http.calls == []


# ── no session bar (C7) ──────────────────────────────────────────────────────────────────────────────────────────
def gone(sym, cached_at=GOOD_AT, last_day=P_ISO):
    return {"symbol": sym, "last_day": last_day, "cached_at": cached_at}


def gg(sym, gain, day=S_ISO):
    return {"_id": f"{day}|{sym}", "date": day, "symbol": sym, "ctx": {"reg_gain_pct": gain}}


def test_a_move_without_a_bar_is_listed_with_no_number():
    db = Db({"gajjala_reads": [gg("MMMM", 12.0)]})
    got = SRC.moved_without_bar(db, S, [gone("ZZZZ", cached_at=0), gone("MMMM")], {"ZZZZ": "XNAS"})
    assert got["total"] == 2 and [r["symbol"] for r in got["rows"]] == ["MMMM", "ZZZZ"]        # A to Z
    m, z = got["rows"]
    assert (m["reason"], m["reason_text"]) == ("gg_read", "Up on the stored Gajjala read for 12-29. Last daily bar 12-28")
    assert (z["reason"], z["reason_text"]) == ("refetch", "Price history is waiting for a refetch. Last daily bar 12-28")
    assert all(r[k] is None for r in got["rows"] for k in ("close", "prev_close", "chg_pct", "dollar_vol", "bar_as_of"))
    assert [c["key"] for c in m["chips"]] == ["exchange"] and z["chips"] == []
    assert "12.0" not in str(got)                                          # the gain itself is never stored


@pytest.mark.parametrize("reads", [[], [gg("MMMM", 0)], [gg("MMMM", -3.0)], [gg("MMMM", None)], [gg("MMMM", True)],
                                   [gg("MMMM", float("nan"))], [gg("MMMM", 9.0, P_ISO)], [{"_id": 1, "date": S_ISO, "symbol": "MMMM"}]])
def test_NEGATIVE_no_shown_move_is_only_counted(reads):
    assert SRC.moved_without_bar(Db({"gajjala_reads": reads}), S, [gone("MMMM"), gone("NNNN", None)], {}) == {"total": 0, "rows": []}


def test_NEGATIVE_a_known_otc_name_is_not_listed():
    db = Db({"gajjala_reads": [gg("MMMM", 12.0)]})
    assert SRC.moved_without_bar(db, S, [gone("MMMM")], {"MMMM": "OTC Link"})["total"] == 0


# Our price store holds some class shares dotted; the Gajjala reads spell them with a dash (scanner.py).
@pytest.mark.parametrize("stored, read", [("MM.A", "MM-A"), ("MM-A", "MM-A"), ("MM.WS", "MM.WS")])
def test_a_dotted_class_share_is_not_missed(stored, read):
    got = SRC.moved_without_bar(Db({"gajjala_reads": [gg(read, 12.0)]}), S, [gone(stored)], {})
    assert [(r["symbol"], r["reason"]) for r in got["rows"]] == [(stored, "gg_read")]


@pytest.mark.parametrize("read", ["MM-B", "MM", "MMA"])
def test_NEGATIVE_another_share_of_the_company_does_not_list_it(read):
    assert SRC.moved_without_bar(Db({"gajjala_reads": [gg(read, 12.0)]}), S, [gone("MM.A")], {})["total"] == 0


def test_NEGATIVE_a_dotted_name_known_otc_under_its_dash_spelling_is_not_listed():
    db = Db({"gajjala_reads": [gg("MM-A", 12.0)]})
    assert SRC.moved_without_bar(db, S, [gone("MM.A")], {"MM-A": "OTC Link"})["total"] == 0


@pytest.mark.parametrize("dash", [price_doc("MM-A", 6.0, 5.0), price_doc("MM-A", 5.0, 4.9, last=P)])
def test_NEGATIVE_a_dead_dotted_duplicate_of_a_stored_name_is_not_listed(dash):
    """The same share stored twice, the dotted record stale: only the dash one may speak for it."""
    old = price_doc("MM.A", 2.0, 1.0, last=date(2026, 9, 1), cached_at=0)
    for docs in ([old, dash], [dash, old]):
        quotes, cov, no_bar = SRC.quotes_of(docs, S, P)
        got = SRC.moved_without_bar(Db({"gajjala_reads": [gg("MM-A", 12.0)]}), S, no_bar, {})
        assert "MM.A" not in [r["symbol"] for r in got["rows"]] and cov["stored"] == 2
        assert [r["symbol"] for r in got["rows"]] == ([] if quotes else ["MM-A"])
    assert [n["symbol"] for n in SRC.quotes_of([old], S, P)[2]] == ["MM.A"]                    # alone, it stays


@pytest.mark.parametrize("dotted_at, dash_at, state", [
    (GOOD_AT, GOOD_AT, C.CLOSED), (NOON_AT, GOOD_AT, C.CLOSED), (GOOD_AT, NOON_AT, C.BEFORE_CLOSE)])
def test_NEGATIVE_one_share_stored_twice_takes_one_seat(dotted_at, dash_at, state):
    """Both spellings carry a session bar: one quote, the dash one's, counted once."""
    pair = [price_doc("MM.A", 6.0, 5.0, cached_at=dotted_at), price_doc("MM-A", 6.0, 5.0, cached_at=dash_at)]
    for docs in (pair, pair[::-1]):
        quotes, cov, no_bar = SRC.quotes_of(docs, S, P)
        assert [(q["symbol"], q["bar_state"]) for q in quotes] == [("MM-A", state)] and no_bar == []
        assert (cov["stored"], cov["both"], cov["closed"], cov["not_confirmed"]) == (2, 1, state == C.CLOSED, state != C.CLOSED)


def test_two_shares_of_one_company_and_a_lone_dotted_one_all_stay():
    docs = [price_doc(s, 6.0, 5.0) for s in ("MM.A", "MM-B", "MM", "NN.A", "QQ.WS")]
    quotes, cov, _ = SRC.quotes_of(docs, S, P)
    assert [q["symbol"] for q in quotes] == ["MM.A", "MM-B", "MM", "NN.A", "QQ.WS"] and (cov["both"], cov["bad"]) == (5, 0)


# ── not a share (V4) ─────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("sym", ["^MMMM", "MMM-USD", "MM=F", "MMM=X", "MMMMMM", "M1"])
def test_NEGATIVE_an_index_a_coin_or_a_future_is_no_candidate_and_is_counted(sym):
    for last in (S, P):
        quotes, cov, no_bar = SRC.quotes_of([aaaa_doc(), price_doc(sym, 60.0, 40.0, last=last)], S, P)
        assert [q["symbol"] for q in quotes] == ["AAAA"] and no_bar == []
        assert (cov["stored"], cov["both"], cov["closed"], cov["no_session_bar"], cov["bad"]) == (2, 1, 1, 0, 1)


# ── the full frames ──────────────────────────────────────────────────────────────────────────────────────────────
ROW = {"symbol": "AAAA", "close": 6.0, "prev_close": 4.0}


def test_the_full_frame_has_the_house_shape():
    df = SRC.frames_of(Db({"price_cache": [aaaa_doc()]}), [ROW], S, P)["AAAA"]
    assert list(df.columns) == ["open", "high", "low", "close", "volume"] and len(df) == len(AAAA)


def moved_close(d):
    d["bars"][-1]["close"] = 6.01


def moved_prev(d):
    d["bars"][-2]["close"] = 4.01


def restamped(d):
    d["cached_at"] = NOON_AT


def appended(d):
    d["bars"].append(bar(date(2026, 12, 30), 6, 6, 6, 6, 1))


def junk(d):
    d["bars"] = "junk"


@pytest.mark.parametrize("change", [moved_close, moved_prev, restamped, appended, junk, None])
def test_NEGATIVE_a_name_that_moved_between_the_two_reads_fails_the_build(change):
    doc = aaaa_doc()
    db = Db({"price_cache": [doc] if change else []})
    if change:
        change(db.data["price_cache"][0])
    with pytest.raises(SRC.BuildFailed, match="frame:AAAA"):
        SRC.frames_of(db, [ROW], S, P)
    assert SRC.frames_of(db, [ROW], S, P, strict=False) == {}              # whole market: a true "no bars"


def test_NEGATIVE_a_raising_find_is_a_fault_in_both_modes():
    db = Db({"price_cache": [aaaa_doc()]})
    db.fail.add("price_cache")
    for strict in (True, False):
        with pytest.raises(SRC.BuildFailed, match="read:price_cache"):
            SRC.frames_of(db, [ROW], S, P, strict=strict)
