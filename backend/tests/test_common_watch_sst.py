"""Common Watch: the Minervini adapter over SEPA Short Term (contract 3.5, traps 12, 13, 14, 15, 20, 2026-12-26).

Invented rows go through the real `short_term.build.serve` and `filters.cap`, so the codes and words are the shipped
ones. The memo, the market state, the deal file and the clock are injected."""
import json
import threading
import time
from datetime import datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from common_watch import build as B
from common_watch import constants as CC
from common_watch import schema as SC
from common_watch.adapters import sst as A
from sepa import deal_status as DS
from sepa.short_term import build as SB
from sepa.short_term import cross as X
from sepa.short_term import filters as F
from sepa.short_term import rules as R

ET = ZoneInfo("America/New_York")
SAT = datetime(2026, 12, 26, 12, 0, tzinfo=ET)
MON_11 = datetime(2026, 12, 28, 11, 0, tzinfo=ET)
MON_17 = datetime(2026, 12, 28, 17, 0, tzinfo=ET)
CLEAR = ("AAA", "BBB", "CCC", "SPL", "RSU", "LIQ", "OUT", "FAIL", "EXT", "WIDE", "OLD", "FORM", "PPP")


def rec(sym, status=DS.NO_DEAL_FOUND, **kw):
    if status == DS.NO_DEAL_FOUND:
        return {"symbol": sym, "status": status, "known_from": "2026-12-25T04:00:00Z", **kw}
    return {"symbol": sym, "status": status, "role": "target", "first_public_at": "2026-11-02T13:00:00Z", **kw}


DEALS = DS.validate({"schema": DS.SCHEMA, "reviewed_at": "2026-12-24", "records": [
    *(rec(s) for s in CLEAR), rec("OLDREV", known_from="2026-12-10T15:00:00Z"), rec("MIX", DS.MIXED),
    rec("DONE", DS.COMPLETED, status_history=[{"status": DS.COMPLETED, "at": "2026-12-01T13:00:00Z"}])]})


def row(sym="AAA", rule="SST-5W", state=F.READY, set_on="2026-12-18", pivot=100.0, stop=94.0, last=98.0, cross=None, **kw):
    cx = {"state": X.NOT_CROSSED, "sessions_ago": None, "lost_since_on": None, "stop_valid": True,
          "dist_pct": (last / pivot - 1) * 100, **(cross or {})}
    return {"symbol": sym, "rule": rule, "state": state, "pivot": pivot, "stop": stop, "last_close": last, "cross": cx,
            "facts": {"pivot_set_on": set_on} if set_on else {}, "reasons": [], "tags": [], "close_date": "2026-12-24",
            "rs": 90, "liquidity": {"liquid": True, "known": True, "avg_dollar_vol": 41e6},
            "trend200": {"falling": False, "price_under": False}, **kw}


def out(sym="OUT"):
    return row(sym, state=F.BUY_READY, last=100.5, cross={"state": X.CROSSED, "sessions_ago": 0})


def entry(rows, session="2026-12-24", as_of="2026-12-24", split_read=True, **counts):
    return {"rows": rows, "names": {}, "as_of": as_of, "as_of_fixed": None, "session": session, "built_ts": 1000.0,
            "built_at": "2026-12-26T09:41:00-05:00", "splits_on_file": {"checked": split_read},
            "counts": {"read": 3433, "no_bars": 0, "stale": 0, "unreadable": {}, **counts}}


def rd(e, regime=F.REGIME_OK, state="ready", held="same", clock=1000.0):
    calls = []

    def serve(ent, **kw):
        calls.append(kw)
        return SB.serve(ent, deals_doc=DEALS, **kw)
    return SimpleNamespace(cached=lambda now: {"state": state, "entry": e, "reason": "boom"},
                           held=lambda now: e if held == "same" else held, key=lambda now: ("d", "scan"), serve=serve,
                           market=lambda: {"state": regime}, deals_mtime=lambda: 7, ttl=lambda: 3600.0,
                           clock=lambda: clock, calls=calls)


@pytest.fixture(autouse=True)
def nothing_is_fetched_or_written(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("a fetch, a write or a regime read")
    monkeypatch.setattr(SB, "current_regime", boom)
    from setups import universe as U
    monkeypatch.setattr(U, "is_bull_regime", boom)
    import urllib.request
    import requests
    monkeypatch.setattr(urllib.request, "urlopen", boom)
    monkeypatch.setattr(requests.sessions.Session, "request", boom)
    import pymongo.collection as pc
    for name in ("insert_one", "insert_many", "update_one", "update_many", "replace_one", "delete_one", "delete_many",
                 "bulk_write"):
        monkeypatch.setattr(pc.Collection, name, boom)


def judged(rows, now=SAT, regime=F.REGIME_OK, **kw):
    return A.judge(A.read(now, rd(entry(rows, **kw), regime)), now)


def one(r, **kw):
    (got,) = judged([r], **kw)["rows"]
    return got


# ── what a card shows ────────────────────────────────────────────────────────────────────────────────────────────
def test_a_ready_row_is_armed_with_its_own_levels_evidence_and_chart():
    j = judged([row()])
    (r,) = j["rows"]
    assert (j["status"], j["status_text"], j["trade_date"]) == ("last_session", "bars through 12-24", "2026-12-24")
    assert j["coverage"] == {"n": 3433, "of": 3433, "text": "3,433 names read, 1 rows"}
    assert j["read_at"] == "2026-12-26T09:41:00-05:00" and j["slot_block"] is None and j["notes"] == []
    assert (r["state"], r["fold"], r["state_label"], r["native_state"]) == ("armed", None, "armed at the 12-24 close", "ready")
    assert (r["trigger"], r["trigger_word"], r["stop"], r["risk_pct"]) == (100.0, "pivot", 94.0, 6.0)
    assert r["zone"] == {"lo": 100.0, "hi": 101.98, "rule": "pivot to 3% over, at most 0.33R"}
    assert r["exit_text"] == "Stop 94.00. No target rule on file."
    assert r["setup_key"] == "AAA|SST-5W|2026-12-18" and r["setup_words"] == R.RULES["SST-5W"]["title"]
    assert [e["ok"] for e in r["evidence"]] == [True] * 4 and (r["met"], r["checks"]) == (4, 4)
    assert (r["unknown"], r["why_not"], r["block"]) == ([], [], None) and r["missing"] == ["a break over 100.00"]
    assert r["deal"] == {"status": "clear_reviewed", "text": "no deal found as of 12-24", "checked_on": "2026-12-24"}
    assert (r["as_of"], r["fresh_until"]) == ("2026-12-24T13:00:00-05:00", None)
    assert r["chart"] == {"kind": "sst", "url": "/sepa/short-term/chart/SST-5W/AAA", "frame": "weekly",
                          "frame_label": "Weekly", "params": {"rule": "SST-5W"}}


@pytest.mark.parametrize("rule,word", [("SST-5W", "Weekly"), ("SST-MO", "Monthly"), ("SST-PP", "Daily"),
                                       ("SST-CH-LOW", "Daily")])
def test_the_frame_word_is_the_rules_own(rule, word):
    assert one(row(rule=rule, state=F.WATCH))["chart"]["frame_label"] == word


def test_NEGATIVE_a_breakout_at_the_close_is_observed_never_confirmed():
    r = one(out())
    assert (r["state"], r["fold"], r["state_label"]) == ("observed", None, "broke out at the 12-24 close, no live check here")
    assert "confirmed" not in json.dumps(judged([out(), row()])["rows"]) and "observed" not in CC.SLOT_STATES[CC.MINERVINI]


# ── the folds ────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("r,state,fold", [
    (row("NOPE"), "watching", "needs_deal_check"),                                       # nobody looked
    (row("OLDREV"), "watching", "needs_deal_check"),                                     # looked before the pivot was set
    (row("AAA", set_on=None), "watching", "needs_deal_check"),                           # cannot be dated
    (row("MIX"), "watching", "deal"), (row("DONE"), "watching", "deal"),
    (row("MIX", state=F.WATCH, cross={"state": X.STOP_BROKEN}), "watching", "deal"),     # the deal line comes first
    (row("FAIL", state=F.WATCH, cross={"state": X.STOP_BROKEN}), "invalidated", "failed"),
    (row("FAIL", state=F.WATCH, cross={"state": X.CROSSED_AND_LOST}), "invalidated", "failed"),
    (row("FAIL", state=F.WATCH, cross={"state": X.TOUCHED}), "invalidated", "failed"),
    (row("FAIL", state=F.WATCH, cross={"lost_since_on": "2026-12-22"}), "invalidated", "failed"),
    (row("FAIL", state=F.WATCH, cross={"holds_failed_breakout": {"first_cross": "x"}}), "invalidated", "failed"),
    (row("EXT", state=F.WATCH, last=110.0, cross={"state": X.CROSSED, "sessions_ago": 9}), "missed", "extended"),
    (row("WIDE", state=F.WATCH, stop=80.0), "watching", "wide_risk"),
    (row("WIDE", state=F.WATCH, stop=None), "watching", "wide_risk"),
    (row("OLD", state=F.WATCH, last=100.5, cross={"state": X.CROSSED, "sessions_ago": 6}), "missed", "stale"),
    (row("OLD", state=F.WATCH, last=100.5, cross={"state": X.CROSSED, "sessions_ago": 5}), "watching", "forming"),
    (row("FORM", state=F.WATCH), "watching", "forming"),
])
def test_NEGATIVE_every_other_row_has_one_home_and_is_no_card(r, state, fold):
    got = one(r)
    assert (got["state"], got["fold"]) == (state, fold) and got["evidence"] == []


def test_the_fold_words():
    assert one(row("NOPE"))["state_label"] == A.LABEL_DEAL and one(row("NOPE"))["why_not"] == ["deal not checked"]
    assert "older than the pivot" in one(row("OLDREV"))["why_not"][0]
    assert one(row("MIX"))["state_label"] == "cash-and-stock deal pending"


def test_only_sections_1_to_3_in_the_served_order():
    rows = [row("CCC", rs=80), row("BBB", rule="SST-CH-MID"), row("AAA", rs=95), row("PPP", rule="SST-BT", state=F.POOL)]
    assert [r["symbol"] for r in judged(rows)["rows"]][:2] == ["AAA", "CCC"]
    assert {r["symbol"] for r in judged(rows)["rows"]} == {"AAA", "BBB", "CCC"}


def test_no_stable_id_is_said_when_the_pivot_date_is_missing():
    assert "a stored pivot date" in one(row("PPP", rule="SST-PP", state=F.WATCH, set_on=None))["missing"]


# ── market state (trap 12) ───────────────────────────────────────────────────────────────────────────────────────
def test_unknown_then_correction_then_fine_from_the_same_list():
    rows = [row("AAA"), row("BBB"), row("NOPE")]
    unk, cor, ok = (judged(rows, regime=g) for g in (F.REGIME_UNKNOWN, F.REGIME_CORRECTION, F.REGIME_OK))
    assert unk["slot_block"] == "market_unknown" and [r["state"] for r in unk["rows"]].count("armed") == 2
    assert all(A.U_MARKET in r["unknown"] for r in unk["rows"])
    folds = [r["fold"] for r in cor["rows"]]
    assert folds.count("market_blocked") == 2 and folds.count("needs_deal_check") == 1 and None not in folds
    blocked = next(r for r in cor["rows"] if r["fold"] == "market_blocked")
    assert (blocked["state_label"], blocked["block"], blocked["why_not"]) == ("Watch only", "market", [F.MARKET_TEXT])
    assert cor["empty_text"] == "No qualified setup: market in correction" and cor["slot_block"] is None
    assert ok["slot_block"] is None and [r["unknown"] for r in ok["rows"] if r["state"] == "armed"] == [[], []]


def test_NEGATIVE_a_breakout_in_a_correction_is_blocked_too():
    assert one(out(), regime=F.REGIME_CORRECTION)["fold"] == "market_blocked"


def test_the_regime_is_always_handed_in():
    r = rd(entry([row()]), F.REGIME_UNKNOWN)
    A.read(SAT, r)
    assert r.calls == [{"regime": F.REGIME_UNKNOWN, "now": SAT}]


# ── unknown inputs block (D3) ────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_missing_inputs_are_named():
    assert one(row("RSU", rs=None))["unknown"] == [A.U_RS]
    assert one(row("LIQ", liquidity={"liquid": None, "known": False}))["unknown"] == [A.U_LIQ]
    assert one(row(), split_read=False)["unknown"] == [A.U_SPLIT]
    r = one(row("SPL", flags=["possible_split"]))
    assert r["block"] == "split" and F.SPLIT_TEXT in r["why_not"] and r["state"] == "armed"


# ── freshness (trap 20) ──────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_after_the_close_before_the_new_bars_the_list_is_stale():
    raw = A.read(MON_11, rd(entry([row()])))
    assert A.judge(raw, MON_11)["status"] == "last_session"
    j = A.judge(raw, MON_17)
    assert (j["status"], j["status_text"]) == ("stale", "stale: bars through 12-24, 12-28 is missing")
    assert j["rows"][0]["why_not"] == [j["status_text"]] and j["empty_text"] is None
    assert (j["rows"][0]["state"], j["rows"][0]["fold"]) == ("watching", "stale")     # nobody checked it on 12-28's bars
    back = A.judge(raw, MON_11)["rows"][0]                                       # the held raw did not change
    assert (back["why_not"], back["state"], back["fold"]) == ([], "armed", None)
    rebuilt = A.judge(A.read(MON_17, rd(entry([row()], session="2026-12-28"))), MON_17)
    assert rebuilt["status"] == "stale"                                          # rebuilt, but the bars are still old


def test_NEGATIVE_a_stale_list_shows_no_open_row_and_no_plain_armed():
    raw = A.read(MON_11, rd(entry([row("AAA"), out(), row("NOPE")])))
    src = B._source(CC.MINERVINI, A.judge(raw, MON_17), MON_17)
    assert src["cards"] == [] and src["list_total"] == 0 and src["empty_text"] is None
    assert (src["top"]["symbol"], src["top"]["reason"]) == (None, "read is stale")
    folds = {f["key"]: [(r["symbol"], r["state"], r["state_label"]) for r in f["rows"]] for f in src["folds"]}
    assert folds == {"needs_deal_check": [("NOPE", "watching", A.LABEL_DEAL)],
                     "stale": [("OUT", "missed", "broke out at the 12-24 close, no live check here"),
                               ("AAA", "watching", "armed at the 12-24 close")]}
    live = B._source(CC.MINERVINI, A.judge(raw, MON_11), MON_11)
    assert live["top"]["symbol"] == "AAA" and live["cards"][0]["state_label"] == "armed at the 12-24 close"


def test_the_stamp_moves_with_the_build_the_regime_the_deals_and_the_session():
    e = entry([row()])
    s = A.stamp(SAT, rd(e))
    assert s == A.stamp(SAT, rd(e)) and s != A.stamp(SAT, rd(e, F.REGIME_UNKNOWN)) and s != A.stamp(MON_17, rd(e))
    assert s != A.stamp(SAT, rd({**e, "built_ts": 2.0})) and A.stamp(SAT, rd(None))[1] is None


def test_a_current_list_is_never_asked_again_for_its_age_a_stale_one_is_once_the_tabs_time_is_up():
    e = entry([row()])
    assert A.stamp(SAT, rd(e, clock=1000.0 + 9e5)) == A.stamp(SAT, rd(e))
    assert A.stamp(MON_17, rd(e, clock=1000.0 + 3599)) == A.stamp(MON_17, rd(e))
    assert A.stamp(MON_17, rd(e, clock=1000.0 + 3600)) != A.stamp(MON_17, rd(e))


# ── the memo (trap 15) ───────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_cold_or_older_list_is_building_and_a_failed_build_is_unreadable():
    e = entry([row()])
    for r in (rd(None, state="warming"), rd(e, held=None)):
        with pytest.raises(SC.StillBuilding):
            A.read(SAT, r)
    with pytest.raises(SC.SourceUnreadable):
        A.read(SAT, rd(None, state="error"))


@pytest.fixture
def two_hour_old_list(monkeypatch):
    """The real memo and readers over a list past the tab's own time; `_warm` only counts."""
    warms = []
    monkeypatch.setattr(SB, "_scan_key", lambda: "scan")
    monkeypatch.setattr(SB, "_warm", lambda key, builder: warms.append(key))
    monkeypatch.setattr(SB, "_failures", {})

    def put(now, **kw):
        monkeypatch.setattr(SB, "_memo", {SB._key(now): {**entry([row()], **kw), "built_ts": time.time() - 2 * 3600}})
        r = A.default_readers()
        r.regime = [F.REGIME_OK]
        r.market = lambda: {"state": r.regime[0]}
        r.serve = lambda e, **k: SB.serve(e, deals_doc=DEALS, **k)
        return r
    return put, warms


def test_NEGATIVE_a_current_list_is_never_rebuilt_whatever_the_market_state_does(two_hour_old_list):
    put, warms = two_hour_old_list
    r, stamps = put(MON_11), []
    for regime in (F.REGIME_OK, F.REGIME_UNKNOWN, F.REGIME_CORRECTION, F.REGIME_OK):
        r.regime[0] = regime
        stamps.append(A.stamp(MON_11, r))
        assert A.read(MON_11, r)["regime"] == regime
    assert warms == [] and len(set(stamps)) == 3


def test_a_list_behind_the_last_session_is_asked_for_and_may_rebuild(two_hour_old_list):
    put, warms = two_hour_old_list
    r = put(MON_17)
    assert A.read(MON_17, r)["as_of"] == "2026-12-24" and len(warms) == 1


def test_held_entry_and_the_stamp_start_nothing(monkeypatch):
    monkeypatch.setattr(SB, "_spawn", lambda *a, **k: (_ for _ in ()).throw(AssertionError("a build was started")))
    monkeypatch.setattr(SB, "_scan_key", lambda: "scan")
    monkeypatch.setattr(SB, "_memo", {("2026-12-25", "scan"): {"built_ts": 1.0}})
    assert A.held_entry(SAT) is None
    SB._memo[SB._key(SAT)] = {"built_ts": 2.0, "session": "2026-12-24", "as_of": "2026-12-24"}
    assert A.held_entry(SAT)["built_ts"] == 2.0
    r = A.default_readers()
    r.market = lambda: {"state": F.REGIME_UNKNOWN}
    assert A.stamp(SAT, r)[1] == 2.0 and not [t for t in threading.enumerate() if t.name.startswith("sst-build")]


def test_the_raw_is_small_and_plain():
    raw = A.read(SAT, rd(entry([row()], no_bars=2, unreadable={"x": 1}, stale=12)))
    json.dumps(raw, allow_nan=False)
    j = A.judge(raw, SAT)
    assert j["coverage"]["text"] == "3,433 of 3,436 names read, 1 rows"
    assert j["notes"] == ["12 names have no bar for the last session: not read for setups"]
