"""Common Watch core: states, rank, folds, schema (Ajay via Dot, 2026-12-26: "Never promote prior-session triggered/stopped
cards, 9/21 proximity, missing/unknown data or unverified ETF/cash gates into confirmed A+"). Invented rows only.
Every decision D2 / D3 / D4 / D5 negative has its own case here."""
from __future__ import annotations

import json
import math
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from common_watch import constants as CC
from common_watch import folds as FO
from common_watch import rank as RK
from common_watch import schema as SC
from common_watch import states as ST

ET = ZoneInfo("America/New_York")
MON = datetime(2026, 12, 28, 11, 2, 10, tzinfo=ET)
FRESH = "2026-12-28T11:05:30-05:00"
FIXTURE = Path(__file__).parent / "fixtures" / "common_watch" / "state_now.json"
CLEAR = {"status": "clear_reviewed", "text": "no deal found as of 12-26", "checked_on": "2026-12-26"}


def aplus(source=CC.GAJJALA, **kw):
    base = dict(symbol="AAAA", setup_key="k", strategy=source, side="long", setup="kiss_fly", setup_words="Kiss & Fly",
                state="confirmed", state_label="A+", native_state="aplus", trigger=4.2, stop=4.02, fresh_until=FRESH)
    if source == CC.LUK:
        base["deal"] = CLEAR
    return SC.row(**{**base, **kw})


def ready(**kw):
    return SC.row(**{**dict(symbol="EEEE", setup_key="e", strategy=CC.MINERVINI, state="armed", state_label="armed",
                            native_state="ready", trigger=52.1, stop=48.9, deal=CLEAR), **kw})


def live(**kw):
    return SC.judged(**{**dict(status="live", session_live=True, trade_date="2026-12-28"), **kw})


# ───────────────────────────────────────── schema ─────────────────────────────────────────
def test_NEGATIVE_schema_refuses_unknown_words():
    with pytest.raises(KeyError):
        SC.row(state="armed", shares=100)
    with pytest.raises(ValueError):
        SC.row(state="buy now")
    with pytest.raises(ValueError):
        SC.row(state="armed", fold="other")
    with pytest.raises(ValueError):
        SC.judged(status="fine")
    with pytest.raises(KeyError):
        SC.judged(status="live", rowz=[])


def test_rows_never_share_a_default():
    a, b = SC.row(state="armed"), SC.row(state="armed")
    a["deal"]["status"] = "x"
    a["missing"].append("y")
    assert b["deal"]["status"] == SC.DEAL_NONE["status"] == "not_checked" and b["missing"] == []


# ───────────────────────────────────────── state_now ─────────────────────────────────────────
@pytest.mark.parametrize("case", json.loads(FIXTURE.read_text(encoding="utf-8")), ids=lambda c: c["name"])
def test_state_now_shared_fixture(case):
    row = SC.row(state=case["state"], state_label="A+", fresh_until=case["fresh_until"], is_top=True)
    got = ST.state_now(row, datetime.fromisoformat(case["now"]))
    assert got["state"] == case["expect"]
    if case["expect"] == "missed":
        assert (got["state_label"], got["fold"], got["is_top"]) == ("missed: the window passed", "stale", False)
        assert row["state"] == case["state"] and row["is_top"] is True          # the held row is not touched
    else:
        assert got == row


@pytest.mark.parametrize("bad", ["", "soon", "2026-12-28T11:05:30", 5])
@pytest.mark.parametrize("state", ["confirmed", "armed"])
def test_NEGATIVE_an_unreadable_or_naive_clock_fails_closed(state, bad):
    assert ST.state_now(SC.row(state=state, fresh_until=bad), MON)["state"] == "missed"


# ───────────────────────────────────────── D3: who may read confirmed ─────────────────────────────────────────
def test_a_fresh_aplus_of_an_open_session_stays_confirmed():
    r = ST.guard(CC.GAJJALA, aplus(), live(), MON)
    assert (r["state"], r["state_label"], r["fold"]) == ("confirmed", "A+", None)
    assert ST.guard(CC.LUK, aplus(CC.LUK, state_label="A+ (shadow)"), live(), MON)["state"] == "confirmed"


@pytest.mark.parametrize("name,kw", [
    ("triggered", dict(native_state="triggered")), ("stopped", dict(native_state="stopped")),
    ("invalid", dict(native_state="invalid")), ("partial", dict(native_state="partial")),
    ("potential", dict(native_state="forming")), ("all rules met", dict(native_state="all_rules")),
    ("9x21 closeness", dict(native_state="cross_near")), ("runner", dict(native_state="runner")),
    ("ssr or si list", dict(native_state="si_ssr")), ("no stored state", dict(native_state=None)),
    ("no trigger", dict(trigger=None)), ("no stop", dict(stop=None)), ("nan stop", dict(stop=math.nan)),
    ("stop above", dict(stop=4.5)), ("stop equal", dict(stop=4.2)), ("bool stop", dict(stop=True)),
    ("short", dict(side="short", stop=4.5)), ("unknown input", dict(unknown=["market state unknown"])),
    ("split", dict(block="split")), ("market", dict(block="market")), ("folded", dict(fold="extended")),
    ("pending deal", dict(deal={"status": "pending_target", "text": "cash deal pending", "checked_on": None})),
    ("completed deal", dict(deal={"status": "completed", "text": "deal completed", "checked_on": None})),
])
def test_NEGATIVE_never_confirmed(name, kw):
    r = ST.guard(CC.GAJJALA, aplus(**kw), live(), MON)
    assert r["state"] == "missed" and r["fold"] and r["why_not"] and "A+" not in json.dumps(r), name
    assert ST.qualifies(CC.GAJJALA, r, "live")[0] is False


@pytest.mark.parametrize("name,j,now", [
    ("prior session", live(trade_date="2026-12-24"), MON), ("no trade date", live(trade_date=None), MON),
    ("closed", live(status="last_session", session_live=False), MON), ("stale pass", live(status="stale"), MON),
    ("source says not in its window", live(session_live=False), MON),
    ("truthy is not true", live(session_live="yes"), MON),
    ("saturday", live(trade_date="2026-12-26"), datetime(2026, 12, 26, 11, 0, tzinfo=ET)),
    ("holiday", live(trade_date="2026-12-25"), datetime(2026, 12, 25, 11, 0, tzinfo=ET)),
    ("before the first pass", live(), datetime(2026, 12, 28, 2, 0, tzinfo=ET)),
    ("after the last pass", live(), datetime(2026, 12, 28, 20, 6, tzinfo=ET)),
    ("same minute next day", live(), MON + timedelta(days=1)),
])
def test_NEGATIVE_no_open_session_no_confirmed_and_nothing_in_the_open_list(name, j, now):
    for row in (aplus(fresh_until=None), aplus(), SC.row(symbol="B", state="armed", state_label="armed"),
                SC.row(symbol="C", state="observed"), SC.row(symbol="D", state="watching")):
        r = ST.guard(CC.GAJJALA, row, j, now)
        assert r["state"] == "missed" and r["fold"] == "stale" and "A+" not in json.dumps(r), name


def test_a_dead_pass_reads_stale_and_a_closed_day_reads_closed():
    armed = SC.row(symbol="B", state="armed", state_label="armed")
    assert ST.guard(CC.GAJJALA, armed, live(status="stale"), MON)["state_label"] == "read is stale"
    assert ST.guard(CC.GAJJALA, armed, live(status="last_session", session_live=False), MON)["state_label"] == "session closed"


@pytest.mark.parametrize("source", [CC.STOCKFESSOR, CC.MINERVINI, CC.BNF, CC.ANTONACCI, CC.PATTERNS])
def test_NEGATIVE_five_sources_can_never_read_confirmed(source):
    j = live() if CC.PLAYBOOK[source] == "day" else live(status="last_session", session_live=False)
    r = ST.guard(source, aplus(source, deal=CLEAR), j, MON)
    assert r["state"] == "missed" and "A+" not in json.dumps(r)


def test_NEGATIVE_the_word_is_taken_out_of_every_text_of_other_rows():
    r = ST.guard(CC.GAJJALA, SC.row(symbol="B", state="invalidated", state_label="was A+", fold="failed",
                                    why_not=["the A+ stopped"], evidence=[{"key": "a", "label": "A+ bar", "ok": True}]),
                 live(), MON)
    assert "A+" not in json.dumps(r) and r["state_label"] == "invalidated"


# ───────────────────────────────────────── D2: the slot ─────────────────────────────────────────
def test_the_never_slots_are_constants():
    assert set(CC.SLOT_STATES) == {CC.GAJJALA, CC.LUK, CC.MINERVINI}
    assert CC.SLOT_SIDES == {CC.LUK: ("long",)}


@pytest.mark.parametrize("source", [CC.STOCKFESSOR, CC.BNF, CC.ANTONACCI, CC.PATTERNS])
@pytest.mark.parametrize("state", ["confirmed", "armed", "observed"])
def test_NEGATIVE_list_only_sources_never_fill_a_slot(source, state):
    for status in SC.STATUSES:
        row = aplus(source, state=state, deal=CLEAR)
        assert ST.qualifies(source, row, status) == (False, "list_only")
        assert RK.pick(source, [row], status) is None
        top = RK.slot(source, SC.judged(status=status), [row], None)
        assert (top["can_hold"], top["reason_code"], top["reason"]) == (False, "list_only", "list only")


def test_the_three_sources_can_fill_theirs():
    assert ST.qualifies(CC.GAJJALA, aplus(), "live") == (True, None)            # a day deal "not checked" is a tag only
    assert ST.qualifies(CC.LUK, aplus(CC.LUK), "live") == (True, None)
    assert ST.qualifies(CC.MINERVINI, ready(), "last_session") == (True, None)


@pytest.mark.parametrize("kw", [
    dict(state="armed"), dict(state="observed"), dict(state="watching"), dict(state="missed"), dict(state="invalidated"),
    dict(side="short"), dict(side="short", stop=4.5), dict(fold="deal"), dict(unknown=["x"]), dict(block="split"),
    dict(stop=4.3), dict(trigger=None), dict(deal={"status": "pending_target", "text": "", "checked_on": None}),
])
def test_NEGATIVE_gajjala_and_luk_slots_take_a_clean_live_aplus_only(kw):
    for source in (CC.GAJJALA, CC.LUK):
        assert ST.qualifies(source, aplus(source, **kw), "live") == (False, "no_aplus")


@pytest.mark.parametrize("deal", [
    None, {"status": "not_checked", "text": "", "checked_on": None}, {"status": "terminated", "text": "", "checked_on": None},
    {"status": "acquirer", "text": "", "checked_on": None}])
def test_NEGATIVE_an_unchecked_deal_blocks_luk_and_minervini(deal):
    assert ST.qualifies(CC.LUK, aplus(CC.LUK, deal=deal), "live") == (False, "needs_deal_check")
    assert ST.qualifies(CC.MINERVINI, ready(deal=deal), "last_session") == (False, "needs_deal_check")


@pytest.mark.parametrize("kw,code", [
    (dict(state="observed"), "nothing_armed"), (dict(state="confirmed"), "nothing_armed"),
    (dict(block="market"), "market_correction"), (dict(unknown=["RS unknown"]), "nothing_armed"),
    (dict(fold="wide_risk"), "nothing_armed"), (dict(stop=60.0), "nothing_armed")])
def test_NEGATIVE_minervini_takes_an_armed_row_only(kw, code):
    assert ST.qualifies(CC.MINERVINI, ready(**kw), "last_session") == (False, code)


@pytest.mark.parametrize("status", [s for s in SC.STATUSES if s != "live"])
def test_NEGATIVE_a_day_source_that_is_not_live_has_no_pick(status):
    assert RK.pick(CC.GAJJALA, [aplus()], status) is None
    code = RK.slot(CC.GAJJALA, SC.judged(status=status), [aplus()], None)["reason_code"]
    assert code == ("session_closed" if status == "last_session" else status)


@pytest.mark.parametrize("status", [s for s in SC.STATUSES if s != "last_session"])
def test_NEGATIVE_a_swing_source_that_is_not_current_has_no_pick(status):
    assert RK.pick(CC.MINERVINI, [ready()], status) is None


def test_empty_slot_reasons_in_order():
    j = SC.judged(status="last_session")
    blocked = SC.row(symbol="X", state="watching", fold="market_blocked", block="market")
    unread = SC.row(symbol="Y", state="watching", fold="needs_deal_check")
    assert RK.slot(CC.MINERVINI, j, [blocked, unread], None)["reason"] == "market in correction"
    assert RK.slot(CC.MINERVINI, SC.judged(status="last_session", slot_block="market_unknown"), [unread],
                   None)["reason"] == "market state unknown"
    assert RK.slot(CC.MINERVINI, j, [unread, ready(deal=None)], None)["reason"] == "2 needs a deal check"
    assert RK.slot(CC.MINERVINI, j, [], None)["reason"] == "nothing armed"
    assert RK.slot(CC.GAJJALA, live(), [], None)["reason"] == "no A+ now"
    # an armed Luk row is not one deal check away from the slot: the slot takes an A+ only
    assert RK.slot(CC.LUK, live(), [aplus(CC.LUK, state="armed", deal=None)], None)["reason_code"] == "no_aplus"


def test_one_pick_by_state_then_the_tabs_own_order():
    rows = [ready(symbol="W", state="watching"), ready(symbol="A"), ready(symbol="B"), ready(symbol="O", state="observed")]
    assert [r["symbol"] for r in RK.order(rows)] == ["A", "B", "O", "W"]
    assert RK.pick(CC.MINERVINI, rows, "last_session")["symbol"] == "A"
    assert RK.pick(CC.MINERVINI, [ready(symbol="A", unknown=["RS unknown"]), ready(symbol="B")],
                   "last_session")["symbol"] == "B"


# ───────────────────────────────────────── D5: lists and folds ─────────────────────────────────────────
def test_five_different_tickers_the_top_first_the_rest_as_badges():
    rows = [aplus(symbol=s, setup_key=f"{s}{i}", setup=f"s{i}") for i in (1, 2) for s in "ABCDEFG"]
    top = rows[9]                                                                  # the second setup of C
    cards, total = FO.distinct(rows, top)
    assert [c["symbol"] for c in cards] == ["C", "A", "B", "D", "E"] and total == 7
    assert [c["is_top"] for c in cards] == [True, False, False, False, False]
    assert [x["setup"] for x in cards[0]["also_setups"]] == ["s1"] and cards[0]["setup"] == "s2"
    assert rows[0]["also_setups"] == []                                            # the judged rows stay as they were


def test_long_and_short_of_one_ticker_are_one_card():
    cards, total = FO.distinct([aplus(CC.LUK), aplus(CC.LUK, side="short", state="observed", setup="undercut")], None)
    assert total == 1 and cards[0]["also_setups"][0]["side"] == "short"


def test_NEGATIVE_no_folded_or_ended_row_is_promoted_to_a_free_place():
    rows = [ready(symbol="A"), ready(symbol="B", fold="extended"), ready(symbol="C", state="missed"),
            ready(symbol="D", state="invalidated"), ready(symbol="E", state="watching", fold="forming")]
    opened, folded = FO.split(CC.MINERVINI, rows)
    assert [r["symbol"] for r in opened] == ["A"]
    assert [(f["key"], f["total"]) for f in folded] == [("failed", 1), ("extended", 1), ("stale", 1), ("forming", 1)]


def test_a_fold_of_700_rows_sends_24_and_says_700():
    rows = [ready(symbol=f"S{i}", state="watching", fold="forming", chart=SC.chart("sst", "/x", "weekly", "Weekly"))
            for i in range(700)]
    f = FO.split(CC.MINERVINI, rows)[1][0]
    assert (f["total"], f["shown"], len(f["rows"])) == (700, CC.FOLD_ROWS_MAX, CC.FOLD_ROWS_MAX) and CC.FOLD_ROWS_MAX == 24
    assert tuple(f["rows"][0]) == SC.FOLD_ROW_KEYS and f["rows"][0]["chart"]["kind"] == "sst"
    day = FO.split(CC.GAJJALA, [aplus(state="invalidated", fold="failed", chart=SC.chart("gg_frames", "/x", "5m", "5-min"))])
    assert day[1][0]["rows"][0]["chart"] is None


def test_every_fold_title_is_served_in_order():
    rows = [ready(symbol=k, state="watching", fold=k) for k in reversed(SC.FOLD_KEYS)]
    assert [(f["key"], f["title"]) for f in FO.split(CC.MINERVINI, rows)[1]] == list(SC.FOLDS)


# ───────────────────────────────────────── D4: history ─────────────────────────────────────────
def test_history_is_one_dated_fold_without_the_word():
    rows = [{"symbol": f"H{i}", "side": "long", "setup_words": "Bull Flag", "state_label": "A+", "trigger": 2.0,
             "stop": 1.9, "at": None, "state": "aplus"} for i in range(30)]
    h = FO.history(SC.judged(status="last_session", history={"trade_date": "2026-12-24", "rows": rows, "total": 30}))
    assert (h["title"], h["total"], h["shown"]) == ("History · Thursday 12-24", 30, 24)
    assert "A+" not in json.dumps(h) and tuple(h["rows"][0]) == SC.HISTORY_ROW_KEYS


@pytest.mark.parametrize("h", [None, {}, {"trade_date": "2026-12-24", "rows": [], "total": 0}])
def test_NEGATIVE_no_rows_no_history(h):
    assert FO.history(SC.judged(status="last_session", history=h)) is None


def test_constants_cover_the_nine_sources():
    assert len(CC.SOURCES) == 9 and set(CC.STORED) | set(CC.HEAVY) == set(CC.SOURCES)
    assert set(CC.NAMES) == set(CC.TABS) == set(CC.PLAYBOOK) == set(CC.SOURCES)
    assert [t for _k, t, _s in CC.BLOCKS] == ["Intraday", "Swing", "Long Term"] and CC.CARDS_MAX == 5
