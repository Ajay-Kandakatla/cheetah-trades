"""Antonacci "Top 10 to watch", stage 2 (2026-12-25). Negative cases say NEGATIVE.

1. The closed row's one tag, the short "Holding it back" words and the SEPA Short Term caution.
2. The list on the board reply and one stock's lazy chart, on the frozen world of tests/test_antonacci_build.py. Those
   bars are LENT to other tickers: these names and values cannot choose a number.
3. GSAT and ZS (the user's confirmed deals) are pending targets on every reader; CRWD, the acquirer, is never one.
"""
from __future__ import annotations

import copy
import json
from datetime import date, datetime, timedelta, timezone

import pytest

from sepa import deal_status as DS
from sepa import dual_momentum as DM
from sepa import eligibility as E
from sepa.antonacci import api as A
from sepa.antonacci import build as AB
from sepa.antonacci import candidates as CAND
from sepa.antonacci import constants as K
from sepa.antonacci import holdings as HD
from sepa.antonacci import momentum as M
from sepa.antonacci import top_watch as T
from sepa.short_term import deals as D
from sepa.short_term import filters as F
from sepa.short_term.api import clean
from tests import test_antonacci_build as W
from tests import test_antonacci_top_watch_2026_12_25 as S1
from tests.test_antonacci_build import entry, etf_metas, stock_metas  # noqa: F401 — the frozen world's fixtures
from tests.test_antonacci_fund_ranking_2026_12_25 import client  # noqa: F401

NOW = datetime(2026, 12, 25, 14, 0, tzinfo=W.ET)               # a holiday: the last session is still 12-24
KNOWN = datetime(2026, 12, 25, 18, 0, tzinfo=timezone.utc)
HDR = {"X-User-Email": "reader@example.com"}
SOFT, TEL = "Software - Infrastructure", "Telecom Services"
TARGETS = {"GSAT": ("mixed", "Amazon.com, Inc."), "ZS": ("stock", "CrowdStrike Holdings, Inc.")}


# ═══════════════════════════════════════════ 1. the closed row ════════════════════════════════════════════════════
SETUP = "Setup ready — watch only"                        # pin updated 2026-12-26: his exact words


@pytest.mark.parametrize("deal,split,status,regime,tag", [
    (True, True, "ready", F.REGIME_OK, "Ready"),
    (True, True, "almost", F.REGIME_OK, "Almost"),
    (True, True, "almost", F.REGIME_CORRECTION, "Almost"),
    (True, True, "ready", F.REGIME_CORRECTION, SETUP),
    (True, True, "ready", F.REGIME_UNKNOWN, SETUP),
    (True, True, "ready", None, SETUP),
    (True, False, "ready", F.REGIME_OK, SETUP),
    (True, False, "almost", F.REGIME_OK, "Watch only"),
    (False, True, "ready", F.REGIME_OK, "Check deal"),
    (False, False, "almost", F.REGIME_CORRECTION, "Check deal"),
    (None, True, "ready", F.REGIME_OK, "Check deal"),
    ("yes", True, "ready", F.REGIME_OK, "Check deal"),
    (True, 1, "ready", F.REGIME_OK, SETUP),
    (True, True, "other", F.REGIME_OK, "Watch only"),
])
def test_one_tag_the_first_that_applies(deal, split, status, regime, tag):
    assert T.tag_of(deal_ok=deal, split_ok=split, bill_ok=True, holdings_ok=True, status=status, regime=regime) == tag


def _row(row, **kw):
    (x,) = S1.one(row, **kw)["rows"]
    return x


def held(fund, sym, at=None):
    """A synthetic verified holdings answer (2026-12-26: Ready needs it; the shipped app has none)."""
    return HD.Answer(HD.MEMBER, fund, sym, text="held (test)", listed=True, complete=True, verified=True)


# every input known and passing; the split, the bill and the holdings are test values
PROVEN = {"split_proof": lambda s: True, "bill_check": lambda s: M.Check(M.PASS, "price", 0.3, 0.04), "holdings": held}


def test_ready_needs_the_deal_the_splits_and_a_clear_market():
    good = S1.setup(deal=D.NO_DEAL_FOUND)
    x = _row(good, **PROVEN)
    assert (x["tag"], x["holding"], x["split_ok"]) == ("Ready", ["setup done"], True)
    x = _row(good)
    assert (x["tag"], x["holding"]) == (SETUP, ["setup done", "splits not proven", "Treasury-bill rate not loaded",
                                                "fund holdings not verified"])
    for st in (F.REGIME_CORRECTION, F.REGIME_UNKNOWN):
        x = _row(S1.setup(deal=D.NO_DEAL_FOUND, regime=st), market={"state": st}, **PROVEN)
        assert (x["tag"], x["holding"]) == (SETUP, ["setup done"])


def test_NEGATIVE_an_almost_name_with_an_unchecked_deal_says_check_deal_and_still_what_holds_it():
    long = "deal not checked: the review of 12-25 cannot be dated against this setup (no pivot date)"
    x = _row(S1.setup(row_text=long, **S1.FAR), **PROVEN)
    assert (x["tag"], x["status"]) == ("Check deal", "almost")
    assert x["holding"] == [S1.TOO_FAR, "deal not checked"] and x["deal_text"] == long


def test_NEGATIVE_the_holding_words_never_say_ready():
    rows = [S1.setup(), S1.setup(deal=D.NO_DEAL_FOUND), S1.setup(**S1.FAR), S1.setup(failed=S1.FAILED),
            S1.setup(state="crossed", close=103.0, ago=1)]
    for r in rows:
        for kw in ({}, PROVEN):
            words = " ".join(_row(r, **kw)["holding"])
            assert words and "ready" not in words.lower()


def test_the_caution_is_the_cards_own_short_reason_and_drops_nothing():
    low = {**S1.setup(deal=D.NO_DEAL_FOUND), "rs": 65}
    assert CAND._hidden_on_sst(low, F.REGIME_OK) == "hidden on SEPA Short Term: RS 65"
    x = _row(low, **PROVEN)
    assert (x["caution"], x["holding"], x["tag"], x["status"]) == ("RS 65", ["setup done", "RS 65"], "Ready", "ready")
    x = _row({**low, "liquidity": {"known": True, "liquid": False}}, **PROVEN)
    assert x["caution"] == "RS 65, under $20M a day"
    assert _row({**low, "rs": 90}, **PROVEN)["caution"] is None
    assert _row({**low, "rs": float("nan")}, **PROVEN)["caution"] is None                  # unknown RS is not a caution


def test_the_memo_reads_give_the_same_list_as_the_loader():
    stocks = {"AAA": (S1.BIO, 0.30, [S1.setup()]), "LOW": (S1.BIO, 0.01, [S1.setup()]), "GONE": (S1.CHIP, 0.4, [])}
    a, calls = S1.run(stocks)
    scan = [{"symbol": s, "industry": v[0]} for s, v in stocks.items()]
    names = T.wanted(scan, S1.funds(), S1.SPY)
    assert [names] == calls
    reads = {s: T.own_read(s, S1.frame(stocks[s][1]), sessions=S1.SESSIONS, spy=S1.SPY) for s in names}
    b, calls = S1.run(stocks, reads=reads)
    assert a == b and calls == []
    b, _ = S1.run(stocks, reads={})
    assert b["rows"] == [] and b["dropped"] == {T.D_NO_BARS: 3}


# ═══════════════════════════════════════════ 2. on the board ══════════════════════════════════════════════════════
def live(entry_, **as_name):
    """The frozen SEPA Short Term entry, not fixed to a day (deals read at `NOW`), with rows lent to other tickers:
    live(entry, ZS="CART") adds every CART row as ZS."""
    e = copy.deepcopy(entry_)
    e["as_of_fixed"] = None
    for new, old in as_name.items():
        e["rows"] += [{**copy.deepcopy(r), "symbol": new} for r in entry_["rows"] if r["symbol"] == old]
        e["names"][new] = copy.deepcopy(e["names"][old])
    return e


def scan_of(**label):
    return {"all_results": W._scan_rows() + [{"symbol": s, "industry": lab, "sector": "x"} for s, lab in label.items()]}


def world(entry_, stock_metas_, etf_metas_, names=None, **kw):
    """`names` = {ticker: label}, each lent CART's bars and setups; BUG, IYZ and IGV are lent XBI's bars."""
    names = names or {}
    etfs = {**etf_metas_, **{f: etf_metas_["XBI"] for f in ("BUG", "IYZ", "IGV")}}
    kw.setdefault("sst_entry", live(entry_, **{s: "CART" for s in names}))
    kw.setdefault("scan", scan_of(**names))
    kw.setdefault("stocks", {**stock_metas_, **{s: stock_metas_["CART"] for s in names}})
    kw.setdefault("holdings", held)
    return W.world(entry_, stock_metas_, etfs, **kw)


@pytest.fixture()
def board(entry, stock_metas, etf_metas):                                                   # noqa: F811
    return lambda names=None, **kw: AB.build_reply(now=NOW, readers=world(entry, stock_metas, etf_metas, names, **kw))


def _listed(r):
    return [x["symbol"] for x in r["top_watch"]["rows"]]


def test_the_list_rides_the_board_and_the_row_is_the_cards_own_setup(board):
    r = board()
    t, card = r["top_watch"], r["cards"][0]
    (x,) = t["rows"]
    assert card["symbol"] == x["symbol"] == "CART" and (x["buy_above"], x["stop"], x["close"]) == (
        card["pivot"], card["stop"], card["last_close"])
    assert x["mom_12_1"] == card["mom_12_1"] and x["setup"] == card["rule_title"]
    assert (x["group"], x["fund"], x["deal_ok"], x["tag"]) == ("Biotech", "XBI", True, "Ready")
    assert t["as_of"] == r["as_of"] == "2026-12-24" and t["market"]["state"] == F.REGIME_OK
    json.dumps(r["top_watch"], allow_nan=False)


def stored_only(syms):
    """Per-name lookups on file and no market-wide read: what the live app has."""
    from sepa import split_coverage as SC
    return {s: E.SplitRows([], SC.Evidence(s, W._split_doc(s)["splits"])) for s in syms}


def test_only_a_complete_market_wide_splits_read_makes_it_ready(board):
    x = board()["top_watch"]["rows"][0]                              # the world's reader: a synthetic complete read
    assert (x["split_ok"], x["split_text"], x["tag"], x["holding"]) == (True, "split history proven", "Ready",
                                                                        ["setup done"])
    x = board(splits=stored_only)["top_watch"]["rows"][0]
    assert (x["split_ok"], x["tag"], x["holding"]) == (False, SETUP, ["setup done", "splits not proven"])


@pytest.mark.parametrize("answer", [
    {}, None, {"checks": {}}, {"checks": {E.SPLITS_NOT_READ: {"known": True, "blocks": False}}},
    {"checks": {E.SPLITS_NOT_READ: {"known": True, "blocks": False}, E.SPLIT: {"known": True, "blocks": True}}},
    {"checks": {E.SPLITS_NOT_READ: {"known": False, "blocks": False}, E.SPLIT: {"known": True, "blocks": False}}},
    {"checks": {E.SPLITS_NOT_READ: {"known": True, "blocks": False},
                E.SPLIT: {"known": True, "blocks": False, "possible": ["2026-05-01"]}}},
])
def test_NEGATIVE_an_unclear_split_answer_is_not_proven(answer):
    got = {"session": W.AS_OF, "rd": AB.Readers(*[None] * 7, judge=lambda *a: answer),
           "hv": {"top": {"splits": {"AAA": [], "BBB": None}, "frames": {}}}}
    prove = AB._split_proof(got, NOW)
    assert prove("AAA") is False and prove("BBB") is False and prove("ZZZ") is False


def test_NEGATIVE_with_no_proof_file_every_name_reads_splits_not_proven(board, monkeypatch):
    """The app's own reader with SPLIT_MARKET_READ not set, as shipped."""
    from sepa import split_market_read as MR
    from short_interest.ssr_lists import SSR_COLL
    monkeypatch.delenv(MR.ENV, raising=False)

    def shipped(syms):
        return DM.read_splits(syms, db={W.SB.SPLITS_COLL: DM._Served([W._split_doc(s) for s in syms]),
                                        SSR_COLL: DM._Served([])})
    r = board({"PANW": SOFT}, splits=shipped, deals_doc=None)
    assert r["top_watch"]["rows"] and all(
        x["split_ok"] is False and x["tag"] in (T.TAG_DEAL, T.TAG_SETUP) and "splits not proven" in x["holding"]
        for x in r["top_watch"]["rows"])


def test_NEGATIVE_a_failed_splits_read_is_not_proven_and_never_sinks_the_board(board):
    def down(syms):
        raise RuntimeError("down")
    r = board(splits=down)
    assert r["state"] == "ready" and _listed(r) == ["CART"] and r["top_watch"]["rows"][0]["split_ok"] is False


def test_one_more_find_only_for_stocks_the_board_did_not_read(board):
    calls, asked = [], []
    imap = W._imap("unverified")                                   # no industry qualifies: the board reads no stock

    def splits(syms):
        asked.append(list(syms))
        return W.splits_on_file(syms)
    r = board({"PANW": SOFT}, calls=calls, splits=splits, imap=imap)
    loads = [s for k, s in calls if k == "load"]
    assert len(loads) == 2 and set(T.FUNDS) <= set(loads[0]) and set(loads[1]) == {"CART", "PANW"}
    assert asked == [["CART", "PANW"]], "one splits read"
    assert set(_listed(r)) == {"CART", "PANW"} and r["cards"] == [] and r["splits_reason"] is None
    calls.clear()
    board(calls=calls)
    assert len([1 for k, _ in calls if k == "load"]) == 2, "CART was read by the board: no third find"


def test_NEGATIVE_a_list_that_cannot_be_read_or_built_is_named_and_the_board_still_builds(board, monkeypatch):
    def boom(*a, **k):
        raise KeyError("x")
    monkeypatch.setattr(T, "build", boom)
    r = board()
    assert W._syms(r) == ["CART"] and r["top_watch"]["rows"] == []
    assert r["top_watch"]["text"] == "Top 10 not built: KeyError"
    monkeypatch.setattr(T, "read_funds", boom)
    assert board()["top_watch"]["text"] == "Top 10 not built: KeyError"


def test_NEGATIVE_a_failed_read_is_never_kept_in_the_memo(monkeypatch):
    monkeypatch.setattr(AB, "_memo", {})
    n = []

    def fn(retry):
        def go():
            n.append(1)
            return {"view": {"splits_reason": None}, "retry": retry}
        return go
    AB._heavy_cached(("k",), fn(True))
    AB._heavy_cached(("k",), fn(False))
    AB._heavy_cached(("k",), fn(False))
    assert len(n) == 2


@pytest.mark.parametrize("sst,words", [
    ({"state": "warming", "entry": None}, "SEPA Short Term list not ready: still building"),
    ({"state": "error", "entry": None, "reason": "bars down"}, "SEPA Short Term list not ready: bars down"),
])
def test_NEGATIVE_no_short_term_list_means_no_rows_with_the_reason(board, sst, words):
    r = board(sst=lambda now: sst)
    assert r["state"] == "ready" and r["top_watch"]["rows"] == [] and r["top_watch"]["text"] == words


def test_NEGATIVE_the_session_unknown_means_no_rows(board, monkeypatch):
    monkeypatch.setattr(AB, "_session_of", lambda now: None)
    assert board()["top_watch"]["text"] == T.SESSION_NOT_KNOWN


def test_in_a_correction_the_rows_stay_and_never_read_ready(board):
    r = board(market=lambda: {"state": F.REGIME_CORRECTION, "reason": "x"})
    assert r["cards"] == [] and _listed(r) == ["CART"]
    assert r["top_watch"]["rows"][0]["tag"] == SETUP and "setup done" in r["top_watch"]["rows"][0]["holding"]
    assert r["top_watch"]["market"]["text"].startswith("Market in correction: wait.")


def test_the_list_changes_no_card_gate_or_fold(board, monkeypatch):
    a = board({"PANW": SOFT})
    monkeypatch.setattr(T, "build", lambda **k: {"rows": []})
    b = board({"PANW": SOFT})
    assert "PANW" in _listed(a)
    a.pop("top_watch"), b.pop("top_watch")
    assert json.dumps(a, default=str) == json.dumps(b, default=str)


# ── one stock's chart ────────────────────────────────────────────────────────────────────────────────────────────
def _stock(sym, rd, monkeypatch):
    monkeypatch.setattr(K, "ANTONACCI_ON", True)
    return A.antonacci_stock_reply(sym, now=NOW, readers=rd)


@pytest.mark.parametrize("regime,tag", [(F.REGIME_OK, "Ready"), (F.REGIME_CORRECTION, SETUP)])
def test_a_listed_stocks_chart_is_the_cards_chart_with_its_own_tag(
        regime, tag, board, monkeypatch, entry, stock_metas, etf_metas):                            # noqa: F811
    got = _stock(" cart ", world(entry, stock_metas, etf_metas, market=lambda: {"state": regime}), monkeypatch)
    card = clean(board()["charts"]["CART"])
    ch = got["chart"]
    assert got["state"] == "ready" and got["as_of"] == "2026-12-24" and ch["role"] == "stock"
    assert ch["bars"] == card["bars"] and ch["lines"] == card["lines"] and ch["markers"] == card["markers"]
    assert {k: ch["levels"][k] for k in ("pivot", "stop", "stop_source")} == {
        k: card["levels"][k] for k in ("pivot", "stop", "stop_source")}
    assert ch["header"]["status"] == ch["levels"]["state"] == tag
    assert {**ch["header"], "status": 0} == {**card["header"], "status": 0}
    json.dumps(got, allow_nan=False)


@pytest.mark.parametrize("sym", ["MOD", "XBI", "SPY", "", "../x", "ZZZZ"])
def test_NEGATIVE_a_stock_off_the_list_is_a_named_refusal(sym, monkeypatch, entry, stock_metas, etf_metas):  # noqa: F811
    got = _stock(sym, world(entry, stock_metas, etf_metas), monkeypatch)
    assert got["state"] == "not_in_list" and "not on the Top 10 list now" in got["text"] and "chart" not in got


def test_NEGATIVE_a_board_that_does_not_build_is_an_error_not_an_empty_list(monkeypatch, entry, stock_metas,
                                                                            etf_metas):                # noqa: F811
    def bad():
        raise ValueError("bad")
    got = _stock("CART", world(entry, stock_metas, etf_metas, deal_checks=bad), monkeypatch)
    assert got["state"] == "error" and "deal_checks.json refused" in got["reason"]


def test_NEGATIVE_the_stock_chart_reads_no_minute_bar(monkeypatch, entry, stock_metas, etf_metas):        # noqa: F811
    def boom(*a, **k):
        raise AssertionError("minute bars")
    for name in ("timing_bars", "_minute_loader", "timing_reply"):
        monkeypatch.setattr(AB, name, boom)
    assert _stock("CART", world(entry, stock_metas, etf_metas), monkeypatch)["state"] == "ready"


def test_NEGATIVE_the_stock_route_is_off_signed_out_and_read_per_call(client, monkeypatch):               # noqa: F811
    seen = []
    monkeypatch.setattr(AB, "stock_chart_reply", lambda s, **k: seen.append(s) or {"state": "ready", "symbol": s})
    url = "/sepa/antonacci/stock/CART"
    assert client.get(url).status_code == 401
    assert client.get(url, headers=HDR).json() == {"state": "off"} and seen == []
    monkeypatch.setattr(K, "ANTONACCI_ON", True)
    assert client.get(url).status_code == 401 and seen == []
    assert client.get(url, headers=HDR).json() == {"state": "ready", "symbol": "CART"}


def test_NEGATIVE_switch_off_reads_nothing():
    def boom(*a, **k):
        raise AssertionError("read with the switch off")
    rd = AB.Readers(sst=boom, serve=boom, scan=boom, imap=boom, load=boom, splits=boom, market=boom)
    assert K.ANTONACCI_ON is False
    assert A.antonacci_reply(readers=rd) == A.antonacci_stock_reply("CART", readers=rd) == {"state": "off"}


def test_the_stock_route_is_matched_by_the_antonacci_router_only():
    from tests import test_antonacci_source_guard as G
    hits = G.matching(G.registrations(G.MAIN_SRC), "/sepa/antonacci/stock/CART")
    assert [(p, o) for _l, p, o in hits] == [("/sepa/antonacci/stock/{symbol}", "sepa.antonacci.api")]


# ═══════════════════════════════════════════ 3. GSAT, ZS and CRWD ═════════════════════════════════════════════════
PIVOTS = ["2026-11-02", "2026-12-26", "2027-03-01", None]


@pytest.mark.parametrize("sym", sorted(TARGETS))
def test_the_records_say_only_what_we_were_given(sym):
    kind, acquirer = TARGETS[sym]
    r = DS.records(DS.load())[sym]
    assert (r["role"], r["type"], r["status"], r["acquirer"]) == ("target", kind, kind, acquirer)
    assert r["cash_per_share"] is None and r["first_public_at"] is None and r["agreement_date"] is None
    assert DS.known_from(r) == KNOWN and r["terms_history"][0]["at"] == r["known_from"]
    (ev,) = r["evidence"]
    assert (ev["form"], ev["accession"], ev["accepted_at"]) == ("press release", None, None)
    assert "the page was not opened here" in ev["read"] and "earlier and is not dated here" in r["note"]


@pytest.mark.parametrize("sym", sorted(TARGETS))
@pytest.mark.parametrize("at", [KNOWN, date(2026, 12, 25), date(2026, 12, 28), date(2027, 6, 30), date(2029, 1, 2)])
def test_a_pending_target_from_the_day_we_learned_it_on(sym, at):
    s = DS.deal_status(sym, at)
    assert (s["status"], s["kind"], s["never_ready"], s["acquirer"]) == (DS.PENDING_TARGET, TARGETS[sym][0], True,
                                                                         TARGETS[sym][1])
    assert s["evidence"]["accepted_at"] is None and s["evidence"]["consideration"]
    for pivot in PIVOTS:
        assert DS.for_pivot(s, pivot)["status"] == DS.PENDING_TARGET
        st = D.status(sym, at, last=100.0)
        row = D.for_row(st, {"facts": {"pivot_set_on": pivot}})
        assert row["status"] == TARGETS[sym][0] in D.BLOCKING and row["last_vs_terms_pct"] is None


@pytest.mark.parametrize("sym", sorted(TARGETS))
def test_NEGATIVE_before_we_learned_it_the_name_is_not_checked_never_clear(sym):
    for at in (KNOWN - timedelta(seconds=1), date(2026, 12, 24)):
        assert DS.deal_status(sym, at)["status"] == DS.NOT_CHECKED
        assert DS.deal_status(sym, at)["never_ready"] is True


@pytest.mark.parametrize("sym", sorted(TARGETS))
@pytest.mark.parametrize("pivot", PIVOTS)
@pytest.mark.parametrize("regime", F.REGIME_STATES)
def test_NEGATIVE_short_term_caps_the_row_at_watch_whatever_the_pivot(sym, pivot, regime):
    st = D.status(sym, NOW)
    for kw in ({}, dict(state="crossed", close=103.0, ago=1), S1.FAR):
        raw = {**S1.setup(deal=D.NO_DEAL_FOUND, **kw), "symbol": sym, "facts": {"pivot_set_on": pivot}}
        raw["state"] = raw["state_detected"]
        out = F.cap(raw, D.for_row(st, raw), regime)
        assert out["state"] == out["state_uncapped"] == F.WATCH and out["market_only_block"] is False
        assert out["needs_deal_check"] is False and out["deal_check"]["status"] == DS.PENDING_TARGET
        assert out["deal_check"]["text"] == DS.KIND_TEXT[TARGETS[sym][0]]


@pytest.mark.parametrize("pivot", PIVOTS)
@pytest.mark.parametrize("regime", F.REGIME_STATES)
def test_NEGATIVE_strong_gsat_and_zs_reach_no_card_fold_or_top_10_row(entry, stock_metas, etf_metas,  # noqa: F811
                                                                       pivot, regime, monkeypatch):
    from supply_demand.sectors import SECTOR_BY_ID
    assert {"ZS", "CRWD"} <= set(SECTOR_BY_ID["cybersecurity"]["sp_tickers"])
    names = {"ZS": SOFT, "GSAT": TEL}
    imap = {**W._imap(), SOFT: W._row(SOFT, "IGV", False), TEL: W._row(TEL, "IYZ", False)}
    e = live(entry, ZS="CART", GSAT="CART")
    for r in e["rows"]:
        if r["symbol"] in names:
            r["facts"] = {**(r.get("facts") or {}), "pivot_set_on": pivot}

    def go(doc):
        return AB.build_reply(now=NOW, readers=world(entry, stock_metas, etf_metas, names, sst_entry=e, imap=imap,
                                                     market=lambda: {"state": regime, "reason": None}, deals_doc=doc))
    r = go(None)                                                               # None = the reviewed file in the repo
    folds = [x["symbol"] for f in r["folds"].values() for x in f]
    assert not set(names) & ({c["symbol"] for c in r["cards"]} | set(folds) | set(_listed(r)))
    assert r["top_watch"]["dropped"][T.D_DEAL] >= 2
    for s in names:
        u = W._u(r, s)
        assert u["outcome"] == "blocked" and u["gates"]["eligibility"]["pass"] is u["gates"]["deal_check"]["pass"] is False
        assert u["gates"]["momentum"]["pass"] is True, "strong, and still out"
    control = go(W.EMPTY)                                                      # the same names with no record: listed
    assert set(names) <= set(_listed(control))


@pytest.mark.parametrize("sym", sorted(TARGETS))
def test_NEGATIVE_the_shared_judge_and_dual_momentum_block_them(sym, stock_metas):                       # noqa: F811
    from sepa.short_term import bars as B
    from tests import test_dual_momentum_v2_2026_12_24 as V2
    fr = B.closed(stock_metas["CART"])["closed"]
    got = E.judge(sym, fr, {"session": W.AS_OF, "splits": W.splits_on_file([sym])[sym]}, NOW)
    assert got["status"] == E.BLOCKED and got["reasons"] == [E.DEAL]
    scan = {"generated_at": 1, "all_results": [{"symbol": sym, "name": sym, "rs_rank": 99, "stage": {"stage": 2}}]}
    lent = {sym: V2.FR["APP"], "SPY": V2.FR["SPY"]}
    out = DM.compute(scan=scan, frame_fn=lent.get, version="v2", bill=V2.flat_bill(), at=NOW)
    (row,) = out["rows"]
    assert row["status"] == E.BLOCKED and E.DEAL in row["reasons"]
    assert out["picks"] == out["research"] == out["needs_deal_check"] == []


def test_NEGATIVE_no_mcp_list_carries_them_and_none_carries_the_top_10(board, monkeypatch):
    from tests import test_mcp_antonacci as MC
    names = {"ZS": SOFT, "GSAT": TEL, "PANW": SOFT}
    imap = {**W._imap(), SOFT: W._row(SOFT, "IGV", False), TEL: W._row(TEL, "IYZ", False)}
    r = board(names, imap=imap, deals_doc=None)
    assert "PANW" in _listed(r)
    monkeypatch.setattr(K, "ANTONACCI_ON", True)
    rdb, _ = MC.rdb_with(MC.snap(r))
    for b in MC.BOARDS:
        got = MC.read(rdb, b, limit=50)
        assert got["status"] in ("ok", "empty")
        text = json.dumps(got, default=str)
        assert "top_watch" not in text and "Top 10" not in text
        assert not {"ZS", "GSAT"} & {x.get("symbol") for x in got["data"]["rows"]}


def test_NEGATIVE_the_fund_list_and_the_funds_do_not_move_for_them(board):
    names = {"ZS": SOFT, "GSAT": TEL}
    a, b = board(names, deals_doc=None), board()
    assert a["funds"] == b["funds"] and a["funds"]["rows"]


def test_NEGATIVE_crwd_is_the_acquirer_and_is_never_read_as_a_target(board):
    assert "CRWD" not in DS.records(DS.load())
    for at in (NOW, date(2027, 6, 30)):
        s = DS.deal_status("CRWD", at)
        assert (s["status"], s["acquirer"], s["text"]) == (DS.NOT_CHECKED, None, "deal not checked")
    assert D.status("CRWD", NOW)["status"] == D.NOT_CHECKED
    r = board({"CRWD": SOFT}, deals_doc=None)
    x = next(x for x in r["top_watch"]["rows"] if x["symbol"] == "CRWD")
    assert (x["tag"], x["fund"], x["deal_text"]) == ("Check deal", "BUG", "deal not checked")
    assert "setup done" in x["holding"] and "deal not checked" in x["holding"]


@pytest.mark.parametrize("sym", sorted(TARGETS))
@pytest.mark.parametrize("end", [DS.TERMINATED, DS.COMPLETED])
def test_only_a_dated_end_moves_a_record_and_only_from_its_day(sym, end):
    doc = DS.load()
    rec = DS.records(doc)[sym]
    rec["status"] = end
    with pytest.raises(ValueError, match="no dated status_history"):
        DS.validate(doc)
    rec["status"] = TARGETS[sym][0]
    rec["status_history"] = [{"at": "2027-04-01T13:00:00Z", "status": end}]
    DS.validate(doc)
    assert DS.deal_status(sym, date(2027, 3, 31), doc=doc)["status"] == DS.PENDING_TARGET
    assert DS.deal_status(sym, date(2027, 4, 1), doc=doc)["status"] == end


# ── fix round 2026-12-25: a target's record ends only by a dated end ─────────────────────────────────────────────
ENDS_LATER = "2027-04-01T13:00:00Z"


def edited(sym, **kw):
    doc = DS.load()
    DS.records(doc)[sym].update(copy.deepcopy(kw))
    return doc


@pytest.mark.parametrize("sym", sorted(TARGETS))
@pytest.mark.parametrize("edit", [
    {"status_history": [{"at": "2026-12-25T19:00:00Z", "status": DS.NO_DEAL_FOUND}]},
    {"status_history": [{"at": "2026-12-25T19:00:00Z", "status": DS.ACQUIRER}]},
    {"status": DS.NO_DEAL_FOUND}, {"status": DS.ACQUIRER}, {"role": "acquirer"},
    {"role": "unknown", "status_history": [{"at": "2026-12-25T19:00:00Z", "status": DS.NO_DEAL_FOUND}]},
    {"status": DS.TERMINATED, "status_history": [{"at": ENDS_LATER, "status": DS.TERMINATED},
                                                 {"at": "2026-12-25T19:00:00Z", "status": DS.NO_DEAL_FOUND}]},
])
def test_NEGATIVE_an_edit_that_would_clear_a_target_without_an_end_is_refused(sym, edit, tmp_path):
    doc = edited(sym, **edit)
    with pytest.raises(ValueError, match=f"{sym} is a deal target"):
        DS.validate(doc)
    p = tmp_path / "deals.json"
    p.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match=f"{sym} is a deal target"):
        D.load(p)


def test_a_review_an_acquirer_note_and_a_suspect_form_read_as_no_deal_stay_valid():
    base = {"known_from": "2026-12-20T15:00:00Z"}
    DS.validate({"schema": DS.SCHEMA, "records": [
        {**base, "symbol": "AAA", "role": "unknown", "status": DS.NO_DEAL_FOUND},
        {**base, "symbol": "BBB", "role": "acquirer", "status": DS.ACQUIRER},
        {**base, "symbol": "CCC", "role": "unknown", "status": DS.SUSPECT,
         "status_history": [{"at": "2026-12-24T15:00:00Z", "status": DS.NO_DEAL_FOUND}]}]})


@pytest.mark.parametrize("sym", sorted(TARGETS))
@pytest.mark.parametrize("end", [DS.TERMINATED, DS.COMPLETED])
def test_NEGATIVE_a_final_status_never_shows_before_its_dated_entry(sym, end, entry, stock_metas,       # noqa: F811
                                                                    etf_metas):                        # noqa: F811
    doc = edited(sym, status=end, status_history=[{"at": ENDS_LATER, "status": end}])
    DS.validate(doc)
    kind = TARGETS[sym][0]
    for at in (KNOWN, date(2026, 12, 26), date(2027, 3, 31), datetime(2027, 4, 1, 12, 59, 59, tzinfo=timezone.utc)):
        s, st = DS.deal_status(sym, at, doc=doc), D.status(sym, at, doc=doc)
        assert (s["status"], s["kind"], s["file_status"], s["never_ready"]) == (DS.PENDING_TARGET, kind, kind, True)
        assert st["status"] == kind in D.BLOCKING and st["gap_day"] is None and st["check"]["status"] == s["status"]
    assert DS.deal_status(sym, ENDS_LATER, doc=doc)["status"] == D.status(sym, ENDS_LATER, doc=doc)["status"] == end
    names = {sym: {"ZS": SOFT, "GSAT": TEL}[sym]}
    r = AB.build_reply(now=NOW, readers=world(entry, stock_metas, etf_metas, names, deals_doc=doc))
    assert sym not in _listed(r) and sym not in {c["symbol"] for c in r["cards"]}
    assert r["top_watch"]["dropped"][T.D_DEAL] >= 1


@pytest.mark.parametrize("rtype,word", [("cash", DS.CONFIRMED_CASH), ("stock", DS.STOCK), ("mixed", DS.MIXED),
                                        (None, DS.SUSPECT), ("unknown", DS.SUSPECT)])
def test_NEGATIVE_before_its_end_a_record_reads_its_types_pending_word(rtype, word):
    doc = edited("ZS", type=rtype, status=DS.TERMINATED, status_history=[{"at": ENDS_LATER, "status": DS.TERMINATED}])
    at = DS.as_moment(date(2027, 1, 15))
    assert DS.file_status(DS.records(doc)["ZS"], at) == word, "the whole record, not cut first"
    assert D.status("ZS", at, doc=doc)["status"] == word and DS.deal_status("ZS", at, doc=doc)["never_ready"] is True


# ── fix round 2026-12-25: a chart asked while there is no list ───────────────────────────────────────────────────
@pytest.mark.parametrize("sst,words", [
    ({"state": "warming", "entry": None}, "SEPA Short Term list not ready: still building"),
    ({"state": "error", "entry": None, "reason": "bars down"}, "SEPA Short Term list not ready: bars down"),
])
def test_NEGATIVE_a_chart_asked_before_the_list_is_ready_never_says_the_stock_left_it(
        sst, words, monkeypatch, entry, stock_metas, etf_metas):                                       # noqa: F811
    for sym in ("CART", "MOD"):
        got = _stock(sym, world(entry, stock_metas, etf_metas, sst=lambda now: sst), monkeypatch)
        assert got == {"state": "error", "symbol": sym, "reason": words}


def test_NEGATIVE_a_built_list_that_no_stock_passes_still_refuses_by_name(monkeypatch, entry, stock_metas,
                                                                          etf_metas):                  # noqa: F811
    monkeypatch.setattr(T, "_choose", lambda reads: None)
    rd = world(entry, stock_metas, etf_metas)
    assert AB.build_reply(now=NOW, readers=rd)["top_watch"]["reason"] == T.NONE_LEFT
    assert _stock("CART", rd, monkeypatch)["state"] == "not_in_list"
