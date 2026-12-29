"""Antonacci tab, "Trending funds" (2026-12-25): a DISPLAY-ONLY list. Negative cases say NEGATIVE.

1. The ranking: only funds in trend whose 12-1 beats SPY's, themes placed by their best fund, stale / short / missing
   funds named and never ranked, SPY or the session unknown = no ranking with the reason. No new formula.
2. It changes nothing else: the board reply without `funds` is byte-identical to the reply before this list existed
   (digests taken on the frozen world with the code of caa74a12), a trending fund never makes a stock qualify, and the
   cards stay empty while holdings, the bill, the market or the splits are not known.
3. The lazy chart route: switch, sign-in, named refusal, the industry row's own chart.

The frames are the frozen fixture bars, lent to other fund symbols: THESE NAMES AND VALUES CANNOT CHOOSE A NUMBER.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
from datetime import date

import pytest

from sepa import eligibility as E
from sepa.antonacci import api as A
from sepa.antonacci import build as AB
from sepa.antonacci import channel as C
from sepa.antonacci import constants as K
from sepa.antonacci import fund_ranking as FR
from sepa.antonacci import momentum as M
from sepa.short_term import bars as B
from sepa.short_term import filters as F
from sepa.short_term.api import clean
from tests import test_antonacci_build as T
from tests.test_antonacci_build import entry, etf_metas, stock_metas  # noqa: F401 — the frozen world's fixtures

AS_OF = T.AS_OF
SESSIONS = B.market_days(date(2025, 1, 1), AS_OF)
HDR = {"X-User-Email": "reader@example.com"}
B_WORD = re.compile("b" + "ounc", re.I)


def judge(sym, frame, facts, at):
    """A fixed eligible answer: these tests are about the fund list, not the shared judge."""
    return {"status": "eligible", "reasons": [], "tags": [], "dollar_vol": 1e9, "last_close": 50.0}


@pytest.fixture()
def W(entry, stock_metas, etf_metas):                                                      # noqa: F811
    def go(etfs=None, **kw):
        kw.setdefault("judge", judge)
        kw.setdefault("splits", lambda syms: {})
        return T.reply(entry, stock_metas, {**etf_metas, **(etfs or {})}, **kw)
    return go


@pytest.fixture(scope="module")
def frames(etf_metas):                                                                     # noqa: F811
    return {s: B.closed(m)["closed"] for s, m in etf_metas.items()}


def with_mom(frame, want):
    """The same bars with the 12-1 window's first close moved so the 12-1 reads `want` (252 bars back: the trend of
    the last bar does not move)."""
    w = M.window_of(SESSIONS)
    out = frame.copy()
    days = [M._d(i) for i in out.index]
    i0, i1 = days.index(w.start), days.index(w.end)
    out.iloc[i0, out.columns.get_loc("close")] = float(out["close"].iloc[i1]) / (1 + want)
    return out


def run(frames_, *, spy_frame, funds=None, sessions=SESSIONS, session=AS_OF, imap=None):
    spy = M.series_momentum("SPY", spy_frame, sessions)
    return FR.rank(funds or FR.load_groups(), frames_, sessions=sessions, session=session, spy=spy, imap=imap or {})


# ═══════════════════════════════════════════ the list file ════════════════════════════════════════════════════════
def test_the_file_holds_the_91_funds_once_each_with_a_scope():
    fs = FR.load_groups()
    assert len(fs) == 91 and {f["scope"] for f in fs.values()} == set(FR.SCOPES)
    from rotation.tracker import SECTOR_ETF
    assert {s for s, f in fs.items() if f["scope"] == "sector"} == set(SECTOR_ETF.values())
    assert {s for s, f in fs.items() if f["group"] == "cyber"} == {"BUG", "HACK", "CIBR"}
    assert fs["BUG"]["scope"] == "narrow" and fs["IGV"]["scope"] == "broad"
    assert "SPY" not in fs
    raw = FR.FUNDS_PATH.read_text(encoding="utf-8")
    assert "not verified holdings" in json.loads(raw)["scope_note"] and not B_WORD.search(raw)


@pytest.mark.parametrize("doc", [
    [], {"schema": 2, "groups": []}, {"schema": 1}, {"schema": 1, "groups": []},
    {"schema": 1, "groups": [{"key": "a", "name": "A", "funds": 3}]},
    {"schema": 1, "groups": [{"key": "a", "name": "A", "funds": [{"symbol": "AA", "scope": "verified"}]}]},
    {"schema": 1, "groups": [{"key": "a", "name": "A", "funds": [{"symbol": "aa", "scope": "broad"}]}]},
    {"schema": 1, "groups": [{"key": "a", "name": "A", "funds": [{"symbol": "AA", "scope": "broad"},
                                                                 {"symbol": "AA", "scope": "broad"}]}]},
    {"schema": 1, "groups": [{"key": "a", "name": "A", "funds": [{"symbol": "AA", "scope": "broad"}]},
                             {"key": "a", "name": "B", "funds": [{"symbol": "BB", "scope": "broad"}]}]}])
def test_NEGATIVE_a_malformed_fund_file_is_refused(doc, tmp_path):
    p = tmp_path / "f.json"
    p.write_text(json.dumps(doc))
    with pytest.raises(ValueError):
        FR.load_groups(p)


def test_NEGATIVE_an_unreadable_fund_file_names_the_reason_and_the_board_still_builds(W, tmp_path, monkeypatch):
    p = tmp_path / "f.json"
    p.write_text("{half")
    monkeypatch.setattr(FR, "FUNDS_PATH", p)
    r = W()
    assert r["state"] == "ready" and T._syms(r) == ["CART"]
    assert r["funds"]["rows"] == [] and r["funds"]["reason"].startswith("fund list not read")


def test_NEGATIVE_a_ranking_that_raises_is_named_and_the_board_still_builds(W, monkeypatch):
    def boom(*a, **k):
        raise KeyError("x")
    monkeypatch.setattr(FR, "rank", boom)
    r = W()
    assert T._syms(r) == ["CART"] and r["funds"]["rows"] == []
    assert r["funds"]["reason"] == "fund list not ranked: KeyError"


# ═══════════════════════════════════════════ the ranking ══════════════════════════════════════════════════════════
def test_ranked_by_12_1_with_each_theme_under_its_best_fund(frames):
    up = frames["XBI"]
    got = run({"BUG": with_mom(up, .51), "HACK": with_mom(up, .15), "XBI": with_mom(up, .30), "IBB": with_mom(up, .35),
               "REZ": with_mom(up, .20), "XOP": frames["XOP"]}, spy_frame=frames["SPY"],
              imap={"Biotechnology": T._row("Biotechnology", "XBI", True, "unverified")})
    assert [(r["symbol"], r["lead"]) for r in got["rows"]] == [("BUG", True), ("HACK", False), ("IBB", True),
                                                               ("XBI", False), ("REZ", True)]
    assert (got["n"], got["in_trend_n"], got["beat_spy_n"]) == (91, 5, 5) and got["reason"] is None
    assert got["as_of"] == "2026-12-24" and got["text"] == "Funds only. No card uses this list."
    b = got["rows"][0]
    assert (b["group"], b["group_name"], b["scope"], b["mapped_label"]) == ("cyber", "Cybersecurity", "narrow", None)
    assert b["holdings"] == "unverified" and b["spy_12_1"] == pytest.approx(0.0448, abs=1e-4)
    assert next(r for r in got["rows"] if r["symbol"] == "XBI")["mapped_label"] == "Biotechnology"
    assert len(got["not_in_cache"]) == 85 and "IGV" in got["not_in_cache"]


def test_state_stop_and_12_1_are_the_industry_rows_own_numbers(W):
    r = W()
    ind = {i["etf"]: i for i in r["industries"]}
    rows = {x["symbol"]: x for x in r["funds"]["rows"]}
    assert set(ind) == {"XBI", "SMH"} <= set(rows)
    for s, i in ind.items():
        x = rows[s]
        assert (x["mom_12_1"], x["stop"], x["dist_to_stop_pct"], x["trend_since"], x["trend_since_on_or_before"]) == (
            i["mom_12_1"], i["state"]["stop_next_session"], i["dist_to_stop_pct"], i["state"]["entry_date"],
            i["state"]["entry_on_or_before"])
        assert x["spy_12_1"] == r["spy"]["mom_12_1"] and x["holdings"] == "verified"


def test_NEGATIVE_not_in_trend_or_not_above_spy_is_not_ranked(frames):
    up = frames["XBI"]
    spy12 = M.series_momentum("SPY", frames["SPY"], SESSIONS).mom_12_1
    got = run({"BUG": with_mom(up, spy12 - .001), "HACK": with_mom(up, spy12 + .001),
               "CIBR": with_mom(frames["XOP"], .90)}, spy_frame=frames["SPY"])
    assert [r["symbol"] for r in got["rows"]] == ["HACK"] and got["rows"][0]["lead"] is True
    assert (got["in_trend_n"], got["beat_spy_n"]) == (2, 1) and got["stale"] == []


def test_NEGATIVE_a_fund_level_with_spy_does_not_beat_it(frames):
    got = run({"BUG": frames["SPY"]}, spy_frame=frames["SPY"])
    assert got["rows"] == [] and got["beat_spy_n"] == 0


def test_NEGATIVE_stale_short_and_broken_funds_are_named_never_ranked(frames):
    up = frames["XBI"]
    w = M.window_of(SESSIONS)
    gap = with_mom(up, .9)
    gap = gap[[M._d(i) != w.start for i in gap.index]]
    got = run({"BUG": up.iloc[:-1], "HACK": up.iloc[-200:], "CIBR": gap, "REZ": with_mom(up, .3)},
              spy_frame=frames["SPY"])
    assert [r["symbol"] for r in got["rows"]] == ["REZ"]
    named = {x["symbol"]: x for x in got["stale"]}
    assert set(named) == {"BUG", "HACK", "CIBR"} and all(x["reason"] for x in named.values())
    assert named["BUG"]["state"] == C.STALE and "older than the session" in named["BUG"]["reason"]
    assert named["HACK"]["state"] == C.NO_HISTORY
    assert named["CIBR"]["reason"] == "12-1 not known: a needed day is missing"
    assert not any("_" in x["reason"] for x in got["stale"]), "words, never a code"


@pytest.mark.parametrize("spy,words", [
    ("missing", "no bars on file"), ("stale", "the last session's bar is not in yet"),
    ("short", "fewer than 253 daily bars"), ("gap", "a needed day is missing"), ("bad", "a bad close on file")])
def test_NEGATIVE_spy_unknown_gives_no_ranking_with_the_reason_in_words(frames, spy, words):
    s = frames["SPY"]
    start = [M._d(i) == M.window_of(SESSIONS).start for i in s.index]
    bad = s.copy()
    bad.loc[start, "close"] = float("nan")
    gap = s[[not x for x in start]]
    assert len(gap) >= M.bars_needed(), "a gap, not a short history"
    f = {"missing": None, "stale": s.iloc[:-1], "short": s.iloc[-100:], "gap": gap, "bad": bad}[spy]
    got = run({"BUG": with_mom(frames["XBI"], .5)}, spy_frame=f)
    assert got["rows"] == [] and got["beat_spy_n"] is None and got["reason"] == f"SPY 12-1 not known: {words}"
    assert "_" not in got["reason"]


def test_every_reason_momentum_gives_a_series_has_its_words():
    import inspect
    codes = {getattr(M, n) for n in re.findall(r"none\((R_[A-Z_]+)", inspect.getsource(M.series_momentum))}
    assert codes and codes <= set(FR.REASON_WORDS)
    assert not any("_" in FR.reason_words(c) or "{" in FR.reason_words(c) for c in codes)


@pytest.mark.parametrize("code,words", [("a_new_code", "a new code"), (None, "no reason given")])
def test_NEGATIVE_an_unknown_reason_code_is_never_served_raw(code, words):
    assert FR.reason_words(code) == words


@pytest.mark.parametrize("session,sessions", [(None, SESSIONS), (AS_OF, []), (AS_OF, SESSIONS[:-1])])
def test_NEGATIVE_the_session_unknown_gives_no_ranking_with_the_reason(frames, session, sessions):
    got = run({"BUG": with_mom(frames["XBI"], .5)}, spy_frame=frames["SPY"], session=session, sessions=sessions)
    assert got["rows"] == [] and got["in_trend_n"] is None and got["reason"] == "the last session is not known"


def test_NEGATIVE_no_house_session_on_the_board_gives_no_ranking(W, monkeypatch):
    monkeypatch.setattr(AB, "_session_of", lambda now: None)
    r = W()
    assert r["funds"]["rows"] == [] and r["funds"]["reason"] == FR.SESSION_NOT_KNOWN and r["cards"] == []


# ═══════════════════════════════════════════ nothing else changes ═════════════════════════════════════════════════
# sha256 of the reply on the frozen world, taken with the code of caa74a12 (before the list) with this file's `judge`
GOLDEN = {"good": "f2a177f047fe0f03d5e18cc1648a449f3d4c5a0262b7ba3c5a5e22ae81fd5a72",
          "shipped_map": "7c83204838b9f82efda0c9da3eee9f5f2fe76a024180f03b4bbb3fc0fe68cad8",
          "filter": "bdb944ddf4b450ebca2fd4966eb6c3ad0d4ba676bbbe08d42e33f7c948585b88",
          "no_bill": "28c5a83fb987bd56cfd5183a0521a1fe1d46f48a163a25919510412e7001cd42"}


def _kw(world):
    return {"good": {}, "shipped_map": {"imap": C.load_industry_map()}, "filter": {"industry_filter": True},
            "no_bill": {"bill": AB._no_bill}}[world]


def _bytes(r):
    r = dict(r)
    r.pop("funds")
    r.pop("top_watch")                                                     # stage 2 (2026-12-25): its own key too
    # 2026-12-28: `ema_overlay` (EMA 9 / 21 / 50) is a display key on each chart; without it the old hashes still match
    r["charts"] = {s: {k: v for k, v in ch.items() if k != "ema_overlay"} for s, ch in r["charts"].items()}
    return json.dumps(clean(r), allow_nan=False).encode()


@pytest.mark.parametrize("world", sorted(GOLDEN))
def test_the_reply_without_funds_is_byte_identical_to_before(W, world):
    assert hashlib.sha256(_bytes(W(**_kw(world)))).hexdigest() == GOLDEN[world]


def test_NEGATIVE_only_the_display_key_is_left_out_of_the_hash(W):
    """A change to any other key of a chart, a new key included, still breaks the frozen hash."""
    def digest(r):
        return hashlib.sha256(_bytes(r)).hexdigest()
    r = W()
    assert r["charts"] and all(ch["ema_overlay"] for ch in r["charts"].values())
    assert digest(r) == GOLDEN["good"] and all("ema_overlay" in ch for ch in r["charts"].values())
    sym = sorted(r["charts"])[0]
    for key in [*r["charts"][sym], "a_new_key"]:
        moved = {**r, "charts": {**r["charts"], sym: {**r["charts"][sym], key: "moved"}}}
        assert (digest(moved) == GOLDEN["good"]) is (key == "ema_overlay"), key
    assert digest({**r, "ema_overlay": []}) != GOLDEN["good"], "excluded on a chart only, never on the reply"


def test_more_trending_funds_change_nothing_but_the_fund_list(W, etf_metas):               # noqa: F811
    lent = {s: etf_metas["XBI"] for s in ("BUG", "HACK", "REZ", "WCLD", "XLK")}
    a, b = W(), W(etfs=lent)
    assert _bytes(a) == _bytes(b)
    assert {r["symbol"] for r in b["funds"]["rows"]} - {r["symbol"] for r in a["funds"]["rows"]} == set(lent)
    assert not set(lent) & set(b["charts"]), "a fund's chart is read lazily, never on the board"


def test_the_funds_ride_the_same_one_find(W, entry, stock_metas, etf_metas):               # noqa: F811
    calls = []
    W(calls=calls)
    loads = [set(s) for k, s in calls if k == "load"]
    assert len(loads) == 2 and set(FR.load_groups()) | {"SPY"} <= loads[0]
    assert loads[1] == {"CART", "MOD"}, "no fund-driven stock read"


def _software_world(etf_metas_):
    imap = {"Software - Infrastructure": T._row("Software - Infrastructure", "IGV", False)}
    scan = {"all_results": [{"symbol": "CRWD", "industry": "Software - Infrastructure", "sector": "Technology"}]}
    return dict(etfs={"BUG": etf_metas_["XBI"], "IGV": etf_metas_["XOP"]}, imap=imap, scan=scan)


def test_NEGATIVE_bug_in_trend_never_qualifies_crwd_its_igv_row_still_blocks(W, etf_metas):  # noqa: F811
    r = W(**_software_world(etf_metas))
    assert "BUG" in [x["symbol"] for x in r["funds"]["rows"]]
    u = T._u(r, "CRWD")
    assert u["etf"] == "IGV" and u["first_fail"] == "industry" and u["gates"]["industry"]["pass"] is False
    assert u["outcome"] == "blocked" and r["cards"] == [] and r["industries"] == []
    assert r["folds"]["blocked_by_market"] == [] and r["folds"]["needs_deal_check"] == []
    assert "BUG" not in json.dumps({k: v for k, v in r.items() if k not in ("funds", "top_watch")})


def test_NEGATIVE_bug_never_stands_in_for_an_igv_row_whose_holdings_are_not_verified(W, etf_metas):  # noqa: F811
    kw = _software_world(etf_metas)
    kw["etfs"]["IGV"] = etf_metas["SMH"]
    kw["imap"]["Software - Infrastructure"] = T._row("Software - Infrastructure", "IGV", False, "unverified")
    r = W(**kw)
    u = T._u(r, "CRWD")
    assert {"BUG", "IGV"} <= {x["symbol"] for x in r["funds"]["rows"]} and r["cards"] == []
    assert u["first_fail"] == "industry" and u["gates"]["industry"]["reason"] == "fund holdings not verified"


@pytest.mark.parametrize("unknown,kw", [
    ("holdings", {"imap": T._imap("unverified")}),
    ("bill", {"bill": AB._no_bill}),
    ("market", {"market": lambda: {"state": F.REGIME_UNKNOWN, "read": False, "reason": "not read"}}),
    ("splits", {"judge": E.judge}),
])
def test_NEGATIVE_cards_stay_empty_while_an_input_is_not_known(W, unknown, kw):
    good = W()
    assert T._syms(good) == ["CART"], "the control: every input known gives the card"
    r = W(**kw)
    assert r["cards"] == [] and r["funds"]["rows"], "funds trend, and still no card"
    if unknown == "splits":
        assert E.SPLITS_NOT_READ in json.dumps(T._u(r, "CART"))


def test_the_memo_key_follows_the_fund_file(monkeypatch, tmp_path):
    a = AB._files_key()
    p = tmp_path / "f.json"
    p.write_text("{}")
    monkeypatch.setattr(FR, "FUNDS_PATH", p)
    assert AB._files_key() != a


def test_the_served_block_is_a_copy_of_the_memo(entry, stock_metas, etf_metas, monkeypatch):  # noqa: F811
    from sepa.short_term import build as SB
    rd = T.world(entry, stock_metas, etf_metas, judge=judge, splits=lambda syms: {})
    monkeypatch.setattr(AB, "default_readers", lambda: rd)
    monkeypatch.setattr(AB, "_memo", {})
    monkeypatch.setattr(SB, "_scan_key", lambda: (1, 2))
    a = AB.build_reply(now=T.NOW)
    before = copy.deepcopy(a["funds"])
    a["funds"]["rows"].clear()
    assert before["rows"] and AB.build_reply(now=T.NOW)["funds"] == before


def test_no_mcp_board_and_no_gate_reads_the_fund_list():
    root = T.Path(__file__).resolve().parents[1]
    for rel in ("sepa/antonacci/candidates.py", "sepa/antonacci/channel.py", "sepa/antonacci/momentum.py",
                "sepa/eligibility.py", "sepa/dual_momentum.py", "mcp_rs/lists.py"):
        src = (root / rel).read_text(encoding="utf-8")
        assert "fund_ranking" not in src and "fund_groups" not in src and '"funds"' not in src, rel


# ═══════════════════════════════════════════ the lazy chart ═══════════════════════════════════════════════════════
def _rd(entry_, stocks, etfs, **kw):
    return T.world(entry_, stocks, etfs, **kw)


def test_a_funds_chart_is_the_industry_rows_own_chart(W, entry, stock_metas, etf_metas, monkeypatch):  # noqa: F811
    monkeypatch.setattr(K, "ANTONACCI_ON", True)
    calls = []
    got = A.antonacci_fund_reply(" xbi ", now=T.NOW, readers=_rd(entry, stock_metas, etf_metas, calls=calls))
    assert got["state"] == "ready" and got["symbol"] == "XBI" and got["as_of"] == "2026-12-24"
    assert got["chart"] == clean(W()["charts"]["XBI"])
    assert calls == [("load", ("SPY", "XBI"))], "one find of two symbols"
    json.dumps(got, allow_nan=False)


@pytest.mark.parametrize("sym", ["CRWD", "SPY", "", "../x", "ZZZZ"])
def test_NEGATIVE_a_symbol_off_the_list_is_a_named_refusal_and_reads_nothing(sym, monkeypatch, entry, stock_metas,
                                                                              etf_metas):  # noqa: F811
    monkeypatch.setattr(K, "ANTONACCI_ON", True)
    calls = []
    got = A.antonacci_fund_reply(sym, now=T.NOW, readers=_rd(entry, stock_metas, etf_metas, calls=calls))
    assert got["state"] == "not_in_list" and "not a fund on this list" in got["text"]
    assert "chart" not in got and calls == []


def test_NEGATIVE_no_bars_no_session_and_a_dead_store_are_named(monkeypatch, entry, stock_metas, etf_metas):  # noqa: F811
    monkeypatch.setattr(K, "ANTONACCI_ON", True)
    rd = _rd(entry, stock_metas, etf_metas)
    got = A.antonacci_fund_reply("BUG", now=T.NOW, readers=rd)
    assert got["state"] == "no_chart" and "holds no bars for BUG" in got["text"]

    def down(syms):
        raise B.BarsUnavailable("down")
    got = A.antonacci_fund_reply("BUG", now=T.NOW, readers=_rd(entry, stock_metas, etf_metas, load=down))
    assert got["state"] == "error" and "price store not readable" in got["reason"]
    monkeypatch.setattr(AB, "_session_of", lambda now: None)
    got = A.antonacci_fund_reply("XBI", now=T.NOW, readers=rd)
    assert got["state"] == "no_chart" and FR.SESSION_NOT_KNOWN in got["text"]


def test_NEGATIVE_a_stale_funds_chart_says_stale(monkeypatch, entry, stock_metas, etf_metas):  # noqa: F811
    monkeypatch.setattr(K, "ANTONACCI_ON", True)
    m = dict(etf_metas["XBI"], frame=etf_metas["XBI"]["frame"].iloc[:-3])
    got = A.antonacci_fund_reply("BUG", now=T.NOW, readers=_rd(entry, stock_metas, {**etf_metas, "BUG": m}))
    assert got["state"] == "ready" and got["chart"]["header"]["status"] == C.STALE
    assert got["chart"]["header"]["mom_12_1"] is None


@pytest.fixture
def client():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    app = FastAPI()
    app.include_router(A.router)
    return TestClient(app)


def test_NEGATIVE_the_route_is_off_signed_out_and_read_per_call(client, monkeypatch):
    seen = []
    monkeypatch.setattr(AB, "fund_chart_reply", lambda s, **k: seen.append(s) or {"state": "ready", "symbol": s})
    url = "/sepa/antonacci/fund/BUG"
    assert client.get(url).status_code == 401
    assert client.get(url, headers=HDR).json() == {"state": "off"} and seen == []
    monkeypatch.setattr(K, "ANTONACCI_ON", True)
    assert client.get(url).status_code == 401 and seen == []
    assert client.get(url, headers=HDR).json() == {"state": "ready", "symbol": "BUG"}


def test_the_fund_route_is_matched_by_the_antonacci_router_only():
    from tests import test_antonacci_source_guard as G
    hits = G.matching(G.registrations(G.MAIN_SRC), "/sepa/antonacci/fund/BUG")
    assert [(p, o) for _l, p, o in hits] == [("/sepa/antonacci/fund/{symbol}", "sepa.antonacci.api")]
