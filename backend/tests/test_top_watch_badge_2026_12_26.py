"""The "Setup ready — watch only" badge (2026-12-26). NEGATIVE cases say NEGATIVE.

His words, relayed: "The watch-only badge should read 'Setup ready — watch only' even when technical scores pass but
bills/holdings are unavailable. Add negative cash-unknown fixture." Every row here is synthetic.
"""
from __future__ import annotations

import inspect
import itertools
import json

import pytest

from sepa.antonacci import build as AB
from sepa.antonacci import holdings as HD
from sepa.antonacci import momentum as M
from sepa.antonacci import top_watch as T
from sepa.short_term import deals as D
from sepa.short_term import filters as F
from tests import test_antonacci_build as W
from tests import test_antonacci_holdings_2026_12_26 as LISTS
from tests import test_antonacci_top_watch_2026_12_25 as S1
from tests import test_top10_stage2_2026_12_25 as S2
from tests.test_antonacci_build import entry, etf_metas, stock_metas  # noqa: F401 — the frozen world's fixtures
from tests.test_top10_stage2_2026_12_25 import board  # noqa: F401

EXACT = "Setup ready — watch only"
NO_BILL, NO_HOLDINGS = "Treasury-bill rate not loaded", "fund holdings not verified"
ALL = dict(deal_ok=True, split_ok=True, bill_ok=True, holdings_ok=True, status="ready", regime=F.REGIME_OK)


def row(setup=None, **over):
    """One row with every input known and passing, but for what `over` replaces."""
    return S2._row(setup or S1.setup(deal=D.NO_DEAL_FOUND), **{**S2.PROVEN, **over})


def bill(value):
    """The stock's real check against a bill of `value` over its own window (its 12-1 is 0.30)."""
    sm = S1.mom("AAA", 0.30)
    b = None if value is None else M.BillReturn(sm.window.start, sm.window.end, value, "2026-12-24", "test bill")
    return lambda sym: M.absolute_check(sm, b)


# ── the negative cash-unknown fixture ────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_cash_unknown_setup_done_and_all_else_passing_is_the_exact_badge_never_ready():
    for check in (None, lambda sym: None, bill(None)):
        x = row(bill_check=check)
        assert (x["status"], x["deal_ok"], x["split_ok"], x["holdings_ok"], x["bill_ok"]) == ("ready", True, True, True,
                                                                                             False)
        assert x["tag"] == EXACT and x["bill_text"] == NO_BILL and x["holding"] == ["setup done", NO_BILL]


def test_NEGATIVE_cash_unknown_on_the_whole_board(board):                                         # noqa: F811
    r = board(bill=AB._no_bill)
    (x,) = r["top_watch"]["rows"]
    assert r["bill"]["loaded"] is False and r["cards"] == []
    assert (x["tag"], x["holding"]) == (EXACT, ["setup done", NO_BILL])
    json.dumps(r["top_watch"], allow_nan=False)


def test_a_bill_known_and_beaten_is_what_ready_needs(board):                                      # noqa: F811
    x = row(bill_check=bill(0.04))
    assert (x["tag"], x["bill_ok"], x["bill_text"]) == ("Ready", True, "12-1 above the Treasury bill")
    assert board()["top_watch"]["rows"][0]["tag"] == "Ready"


@pytest.mark.parametrize("value", [0.30, 0.31, 9.0])
def test_NEGATIVE_a_bill_known_and_not_beaten_is_not_ready(value):
    x = row(bill_check=bill(value + (1e-9 if value == 0.30 else 0)))
    assert (x["tag"], x["bill_ok"]) == (EXACT, False)
    assert x["holding"] == ["setup done", "12-1 not above the Treasury bill"]


def test_NEGATIVE_a_bill_not_beaten_on_the_whole_board(board):                                    # noqa: F811
    x = board(bill=W._bill(9.0))["top_watch"]["rows"][0]
    assert (x["tag"], x["holding"]) == (EXACT, ["setup done", "12-1 not above the Treasury bill"])


@pytest.mark.parametrize("odd", [True, 1, "pass", {"state": "pass"}, M.Check(M.UNKNOWN, None, 1.0, 0.0, None),
                                 M.Check(M.FAIL, "total", 0.01, 0.04, M.R_BELOW_BILL)])
def test_NEGATIVE_only_a_real_pass_counts_as_a_bill(odd):
    x = row(bill_check=lambda sym: odd)
    assert x["bill_ok"] is False and x["tag"] == EXACT


# ── the fund's holdings ──────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("holdings", [
    None, lambda f, s: None, lambda f, s: True, lambda f, s: {"verified": True},
    lambda f, s: HD.Answer(HD.UNKNOWN, f, s, reason=HD.R_PARTIAL, text=HD.LISTED_PARTIAL, listed=True),
    lambda f, s: HD.Answer(HD.MEMBER, f, s, text="held", complete=True), lambda f, s: HD.Answer(HD.NOT_MEMBER, f, s),
])
def test_NEGATIVE_holdings_unknown_is_the_exact_badge_never_ready(holdings):
    x = row(holdings=holdings)
    assert (x["tag"], x["holdings_ok"], x["holding"]) == (EXACT, False, ["setup done", NO_HOLDINGS])
    assert x["holdings_text"].startswith(NO_HOLDINGS)


def test_NEGATIVE_the_app_as_shipped_has_no_list_so_no_row_is_ready(board, monkeypatch):          # noqa: F811
    monkeypatch.delenv(HD.ENV, raising=False)
    x = board(holdings=AB.default_readers().holdings)["top_watch"]["rows"][0]
    assert (x["tag"], x["holdings_text"]) == (EXACT, "fund holdings not verified: no issuer list on hand")


@pytest.mark.parametrize("fund,ticker", [("RWR", "AAA"), ("XBI", "BBB"), ("RWR", "BBB"), ("", ""), (None, None),
                                         ("xbi", "AAA")])
def test_NEGATIVE_an_answer_about_another_fund_or_stock_counts_for_nothing(fund, ticker):
    yes = HD.Answer(HD.MEMBER, "XBI", "AAA", text="held by XBI", complete=True, verified=True)
    assert row(holdings=lambda f, s: yes)["tag"] == "Ready"                  # the control: the row's own fund and stock
    x = row(holdings=lambda f, s: yes._replace(fund=fund, ticker=ticker))
    assert (x["tag"], x["holdings_ok"], x["holdings_text"]) == (EXACT, False, NO_HOLDINGS)      # none of its words


@pytest.mark.parametrize("state", [HD.NOT_MEMBER, HD.UNKNOWN])
def test_NEGATIVE_a_verified_mark_on_an_answer_that_is_no_member_is_not_ready(state):
    x = row(holdings=lambda f, s: HD.Answer(state, f, s, text="words", verified=True))
    assert (x["tag"], x["holdings_ok"], x["holdings_text"]) == (EXACT, False, NO_HOLDINGS + ": words")


@pytest.mark.parametrize("over,why", [
    ({}, "held by XBI: 60% on 2026-12-23"),                                 # the control: a good list
    (dict(rows=[("CART", 1e308), ("BBBB", 1e308)]), "the list on hand is not usable"),
    (dict(published_at="2026-12-27"), "the list on hand is not usable"),                       # after it was read
    (dict(published_at="2026-12-25"), "the list on hand was not published yet on that day"),   # after the session
])
def test_NEGATIVE_one_bad_list_never_empties_the_board(board, monkeypatch, tmp_path, over, why):  # noqa: F811
    assert W.AS_OF.isoformat() == "2026-12-24"
    monkeypatch.setattr(HD, "MAX_AGE_DAYS", 5)                               # made up, only to reach the code behind it
    folder = LISTS.put(tmp_path, LISTS.doc(**{"rows": [("CART", 60.0), ("BBBB", 40.0)], **over}))
    x = board(holdings=HD.reader(folder))["top_watch"]["rows"][0]
    good = not over
    assert (x["symbol"], x["fund"], x["holdings_ok"], x["tag"]) == ("CART", "XBI", good, "Ready" if good else EXACT)
    assert x["holdings_text"] == (why if good else f"{NO_HOLDINGS}: {why}")


def test_the_board_asks_for_the_rows_own_fund_and_the_last_session(board):                        # noqa: F811
    asked = []
    board(holdings=lambda *a: asked.append(a))
    assert asked == [("XBI", "CART", W.AS_OF)]


# ── the tag ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_words_are_his_and_are_one_of_the_served_tags():
    assert T.TAG_SETUP == EXACT and "\u2014" in EXACT
    assert T.TAGS == ("Check deal", "Watch only", "Almost", EXACT, "Ready")


def test_NEGATIVE_ready_needs_every_input_true_and_nothing_else_will_do():
    assert T.tag_of(**ALL) == "Ready"
    for key in ("split_ok", "bill_ok", "holdings_ok", "regime"):
        for bad in (None, False, 1, "yes"):
            assert T.tag_of(**{**ALL, key: bad}) == EXACT, (key, bad)
        assert T.tag_of(**{k: v for k, v in ALL.items() if k != key}) == EXACT, f"{key} missing"
    for deal in (None, False, 1, "yes"):
        assert T.tag_of(**{**ALL, "deal_ok": deal}) == "Check deal"
    assert T.tag_of(**{k: v for k, v in ALL.items() if k != "deal_ok"}) == "Check deal" == T.tag_of()
    assert T.tag_of(**{k: v for k, v in ALL.items() if k != "status"}) == "Watch only"
    assert all(p.default is None for p in inspect.signature(T.tag_of).parameters.values())


def test_every_mix_of_inputs_gives_one_tag_and_an_almost_row_keeps_its_order():
    for deal, split, b, h, reg in itertools.product((True, False), (True, False), (True, False, None),
                                                    (True, False, None), (F.REGIME_OK, F.REGIME_CORRECTION, None)):
        kw = dict(deal_ok=deal, split_ok=split, bill_ok=b, holdings_ok=h, regime=reg)
        good = split and b is True and h is True and reg == F.REGIME_OK
        assert T.tag_of(status="ready", **kw) == ("Check deal" if not deal else "Ready" if good else EXACT)
        assert T.tag_of(status="almost", **kw) == ("Check deal" if not deal else "Almost" if split else "Watch only")


def test_NEGATIVE_an_almost_row_never_says_the_setup_is_ready():
    x = row(S1.setup(deal=D.NO_DEAL_FOUND, **S1.FAR), split_proof=None, bill_check=None, holdings=None)
    assert x["tag"] == "Watch only" and x["holding"] == [S1.TOO_FAR, "splits not proven", NO_BILL, NO_HOLDINGS]
    x = row(S1.setup(deal=D.NO_DEAL_FOUND, **S1.FAR), bill_check=None, holdings=None)
    assert x["tag"] == "Almost" and x["holding"] == [S1.TOO_FAR, NO_BILL, NO_HOLDINGS]


def test_what_is_the_stocks_own_comes_before_what_every_row_shares():
    x = row({**S1.setup(), "rs": 65}, split_proof=None, bill_check=None, holdings=None)
    assert x["tag"] == "Check deal"
    assert x["holding"] == ["setup done", "deal not checked", "RS 65", "splits not proven", NO_BILL, NO_HOLDINGS]


def test_NEGATIVE_the_badge_moves_no_row_no_card_and_no_level(board):                             # noqa: F811
    a, b = board(), board(holdings=AB._no_holdings)
    words = ("tag", "holding", "holdings_ok", "holdings_text")
    for r in (a, b):
        for x in r["top_watch"]["rows"]:
            for k in words:
                x.pop(k)
    assert json.dumps(a, default=str) == json.dumps(b, default=str) and a["cards"]
