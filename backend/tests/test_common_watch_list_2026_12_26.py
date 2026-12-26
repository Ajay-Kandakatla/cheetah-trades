"""👀 Watch List: the visible name and Minervini's blocked cards (Ajay, relayed 2026-12-26 13:35 CT: "watch-only charts in
sections must be labeled blocked/forming, not A+" and "Keep top slots strictly qualified"). Invented rows."""
from __future__ import annotations

import json

import pytest

from common_watch import build as B
from common_watch import constants as CC
from common_watch import folds as FO
from common_watch import schema as SC
from common_watch.adapters import sst as A
from sepa.short_term import filters as F
from tests import test_common_watch_sst as T
from tests.test_common_watch_build import SAT, Fake, Fakes, by_key, warm
from tests.test_common_watch_core import ready

LABEL = "blocked: market in correction"
NAMES = ("AAA", "BBB", "CCC", "FAIL", "EXT", "WIDE", "OLD")           # all with a dated review in T.DEALS


@pytest.fixture(autouse=True)
def clean():
    B.reset()
    yield
    B.reset()


def blocked(sym="A", **kw):
    return ready(**{**dict(symbol=sym, setup_key=sym, state="watching", state_label="Watch only", fold="market_blocked", block="market",
                           why_not=["market in correction"]), **kw})


def served(regime, now=T.SAT, rows=None):
    """The real adapter over the shipped `serve` and `cap`, then the served block."""
    rows = rows if rows is not None else [T.row(s) for s in NAMES] + [T.row("NOPE"), T.row("MIX"), T.row("FORM", state=F.WATCH)]
    return B._source(CC.MINERVINI, A.judge(A.read(T.SAT, T.rd(T.entry(rows), regime)), now), now)


def test_the_visible_name_is_watch_list_and_the_paths_stay():
    assert CC.TITLE == "👀 Watch List" and CC.API_PATH == "/chart-maps/common-watch"
    assert CC.GG_WATCH_TO == "/chart-maps?tab=gajjala_watch&view=gg"


def test_in_a_correction_the_first_five_blocked_rows_are_cards_in_the_folds_order():
    s = served(F.REGIME_CORRECTION)
    fold = next(f for f in s["folds"] if f["key"] == "market_blocked")
    assert (fold["total"], s["blocked_total"], s["list_total"], len(s["cards"])) == (7, 7, 0, CC.CARDS_MAX)
    assert [c["symbol"] for c in s["cards"]] == [r["symbol"] for r in fold["rows"]][:5]
    for c in s["cards"]:
        assert (c["state"], c["state_label"], c["is_top"], c["why_not"]) == ("watching", LABEL, False, [F.MARKET_TEXT])
        assert c["chart"]["kind"] == "sst" and c["chart"]["frame_label"] == "Weekly" and c["evidence"]
        assert c["deal"]["status"] == "clear_reviewed"
    assert (s["top"]["symbol"], s["top"]["reason"]) == (None, "market in correction")
    assert s["empty_text"] == "No qualified setup: market in correction"
    assert "A+" not in json.dumps(s) and not {"armed", "confirmed"} & {c["state"] for c in s["cards"]}


def test_the_fold_itself_did_not_change():
    fold = next(f for f in served(F.REGIME_CORRECTION)["folds"] if f["key"] == "market_blocked")
    assert fold["title"] == "Ready, only the market blocks" and tuple(fold["rows"][0]) == SC.FOLD_ROW_KEYS
    assert {r["state_label"] for r in fold["rows"]} == {A.LABEL_WATCH}


@pytest.mark.parametrize("regime", [F.REGIME_OK, F.REGIME_UNKNOWN])
def test_NEGATIVE_no_blocked_card_when_the_market_is_fine_or_unknown(regime):
    s = served(regime)
    assert s["blocked_total"] == 0 and s["list_total"] == 7 and [c["state"] for c in s["cards"]] == ["armed"] * 5
    assert LABEL not in json.dumps(s) and "market_blocked" not in [f["key"] for f in s["folds"]]
    assert (s["top"]["symbol"] is None) == (regime == F.REGIME_UNKNOWN)


def test_NEGATIVE_a_list_behind_the_last_session_draws_none():
    s = served(F.REGIME_CORRECTION, now=T.MON_17)
    assert (s["status"], s["cards"], s["blocked_total"]) == ("stale", [], 0)
    assert "market_blocked" in [f["key"] for f in s["folds"]]


@pytest.mark.parametrize("row", [
    blocked(deal=dict(SC.DEAL_NONE)), blocked(deal={**SC.DEAL_NONE, "status": "pending_target"}), blocked(block="split"),
    blocked(block=None), blocked(state="armed"), blocked(fold="needs_deal_check"), blocked(fold="forming")])
def test_NEGATIVE_only_a_reviewed_row_that_only_the_market_blocks_is_drawn(row):
    assert FO.blocked(CC.MINERVINI, [row], "last_session") == ([], 0)
    assert FO.blocked(CC.MINERVINI, [blocked()], "last_session")[1] == 1


@pytest.mark.parametrize("source", [s for s in CC.SOURCES if s != CC.MINERVINI])
def test_NEGATIVE_no_other_source_draws_a_blocked_row(source):
    assert FO.blocked(source, [blocked()], "last_session") == ([], 0)


def test_two_setups_of_one_name_are_one_card_and_one_in_the_count():
    cards, total = FO.blocked(CC.MINERVINI, [blocked("A"), blocked("B"), blocked("A", setup_words="Monthly")], "last_session")
    assert ([c["symbol"] for c in cards], total) == (["A", "B"], 2) and cards[0]["also_setups"][0]["state_label"] == LABEL


def test_NEGATIVE_a_blocked_name_is_no_badge_on_another_strategys_card():
    out = by_key(warm(SAT, Fakes(minervini=Fake("minervini", [blocked("A")]), bnf=Fake("bnf", [ready(symbol="A", state="observed")]))))
    assert out["bnf"]["cards"][0]["also"] == []
    assert [a["source"] for a in out["minervini"]["cards"][0]["also"]] == ["bnf"]


def test_a_row_in_a_forming_fold_says_forming_and_keeps_words_that_say_more():
    rows = [ready(symbol="A", state="watching", state_label="watching", fold="forming"),
            ready(symbol="B", state="watching", state_label="dip, no signal candle", fold="forming"),
            ready(symbol="C", state="watching", state_label="watching", fold="stale")]
    for source in CC.SOURCES:
        folds = {f["key"]: [r["state_label"] for r in f["rows"]] for f in FO.split(source, rows)[1]}
        assert folds == {"forming": ["forming", "dip, no signal candle"], "stale": ["watching"]}
    assert rows[0]["state_label"] == "watching"                                    # the judged rows stay as they were
