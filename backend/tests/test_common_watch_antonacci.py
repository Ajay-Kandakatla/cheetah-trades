"""Common Watch: the Antonacci Top 10 adapter (contract 3.7, trap 15, 2026-12-26). Invented rows; the tab's reply is
injected. The rule under test: watch only, whatever the tag says."""
import json
import time
from datetime import datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from common_watch import constants as CC
from common_watch import schema as SC
from common_watch.adapters import antonacci as A
from sepa.antonacci import build as AB
from sepa.antonacci import constants as K
from sepa.antonacci import top_watch as TW
from sepa.short_term import build as SB

ET = ZoneInfo("America/New_York")
SAT = datetime(2026, 12, 26, 12, 0, tzinfo=ET)
MON_17 = datetime(2026, 12, 28, 17, 0, tzinfo=ET)
PR35_TAG = "Setup ready \N{EM DASH} watch only"                    # the wording a later branch adds (PR #35)


def row(sym="AAA", rank=1, tag=TW.TAG_WATCH, deal_ok=True, status=TW.READY, setup_state="ready", **kw):
    return {"rank": rank, "symbol": sym, "group": "Biotech", "fund": "XBI", "group_source": "x",
            "group_note": "our industry label, not the fund's verified holdings", "close": 98.0, "buy_above": 100.0,
            "stop": 94.0, "risk_pct": 6.0, "to_go_pct": 2.0, "mom_12_1": 0.42, "setup": "Mid cheat", "rule": "SST-CH-MID",
            "setup_state": setup_state, "status": status, "missing": None, "tag": tag,
            "holding": [TW.SETUP_DONE, TW.SPLIT_SHORT], "caution": None, "deal_ok": deal_ok,
            "deal_text": "deal checked" if deal_ok else "deal not checked", "split_ok": False,
            "split_text": TW.SPLIT_NOT_PROVEN, **kw}


ALL_PROVEN = {"split_ok": True, "split_text": TW.SPLIT_PROVEN, "bill_ok": True, "bill_text": "12-1 above the Treasury bill",
              "holdings_ok": True, "holdings_text": "on the issuer's list", "holding": [TW.SETUP_DONE]}


def reply(rows=(), reason=None, as_of="2026-12-24", sst_as_of="2026-12-24", state="ready", **kw):
    return {"state": state, "reason": "price store not readable", "built_at": "2026-12-26T17:00:00Z", "charts": {"X": 1},
            "sst": {"as_of": sst_as_of}, "top_watch": {
                "as_of": as_of, "rows": list(rows), "reason": reason, "pool_n": 309, "n_ready": 9, "n_almost": 8,
                "market": {"state": "unknown", "text": "Market state not known: watch only."}, "dropped": {}, **kw}}


def rd(rep=None, on=True, held="ok"):
    asked = []
    h = {"built_ts": 5.0, "session": "2026-12-24", "as_of": "2026-12-24"} if held == "ok" else held

    def nope(*a):
        raise AssertionError("read while the switch is off")
    r = SimpleNamespace(on=lambda: on, held=lambda now: h, last_session=lambda now: "2026-12-24",
                        market=lambda: {"state": "unknown"}, files_key=lambda: 1, splits_key=lambda: 2,
                        reply=lambda now: asked.append(now) or rep, asked=asked)
    if not on:
        r.held = r.last_session = r.market = r.files_key = r.splits_key = r.reply = nope
    return r


def judged(rows, now=SAT, **kw):
    return A.judge(A.read(now, rd(reply(rows, **kw))), now)


# ── the switch ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_switch_off_reads_nothing_and_says_not_running():
    r = rd(on=False)
    assert A.stamp(SAT, r) == (False,)
    j = A.judge(A.read(SAT, r), SAT)
    assert (j["status"], j["status_text"], j["rows"]) == ("not_running", A.OFF, [])
    assert j["trade_date"] is None and j["coverage"]["text"] == "nothing read"


@pytest.mark.parametrize("flag", [False, True])
def test_the_default_reader_asks_the_tabs_own_switch_at_call_time(monkeypatch, flag):
    monkeypatch.setattr(K, "ANTONACCI_ON", flag)
    assert A.default_readers().on() is flag


# ── the rows ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_ten_rows_stay_in_the_list_in_their_rank():
    j = judged([row(f"S{i}", i, tag=(TW.TAG_DEAL if i % 2 else TW.TAG_WATCH), deal_ok=not i % 2) for i in range(1, 11)])
    assert (j["status"], j["status_text"], j["trade_date"]) == ("last_session", "bars through 12-24", "2026-12-24")
    assert [r["symbol"] for r in j["rows"]] == [f"S{i}" for i in range(1, 11)] and {r["fold"] for r in j["rows"]} == {None}
    assert j["coverage"]["text"] == "309 stocks in its groups, 17 pass, 10 listed"
    assert j["notes"] == ["Market state not known: watch only."] and j["read_at"] == "2026-12-26T12:00:00-05:00"


def test_one_row_carries_its_levels_reasons_and_chart():
    (r,) = judged([row()])["rows"]
    assert (r["trigger"], r["trigger_word"], r["stop"], r["risk_pct"]) == (100.0, "buy above", 94.0, 6.0)
    assert r["why_not"] == [TW.SPLIT_SHORT] and r["setup_words"] == "Mid cheat"
    assert r["unknown"] == [TW.SPLIT_NOT_PROVEN, A.NO_HOLDINGS, A.NO_BILL]
    assert r["evidence"][0]["value"] == "+42%" and "not the fund's verified holdings" in r["evidence"][1]["value"]
    assert r["chart"] == {"kind": "antonacci", "url": "/sepa/antonacci/stock/AAA", "frame": "1D", "frame_label": "Daily",
                          "params": {}}


@pytest.mark.parametrize("tag,deal_ok,label", [
    (TW.TAG_READY, True, "Watch only"), (PR35_TAG, True, "Watch only"), ("a word nobody knows", True, "Watch only"),
    (None, True, "Watch only"), (TW.TAG_WATCH, True, "Watch only"), (TW.TAG_ALMOST, True, "watching"),
    (TW.TAG_DEAL, False, "Needs a deal check"), (TW.TAG_READY, False, "Needs a deal check")])
@pytest.mark.parametrize("extra", [{}, ALL_PROVEN])
def test_NEGATIVE_no_tag_arms_a_row_a_ready_one_included(tag, deal_ok, label, extra):
    (r,) = judged([row(tag=tag, deal_ok=deal_ok, **extra)])["rows"]
    assert (r["state"], r["state_label"], r["native_state"]) == ("watching", label, tag)
    assert r["deal"]["status"] == ("clear_reviewed" if deal_ok else "not_checked")
    assert ("deal check" in r["missing"]) is not deal_ok


def test_NEGATIVE_a_setup_that_broke_out_is_observed_not_confirmed_and_no_row_can_hold_the_slot():
    j = judged([row(setup_state="buy_ready", tag=TW.TAG_READY, **ALL_PROVEN)])
    (r,) = j["rows"]
    assert (r["state"], r["state_label"]) == ("observed", "Watch only") and A.BROKE_OUT in r["why_not"]
    assert CC.ANTONACCI not in CC.SLOT_STATES and "A+" not in json.dumps(j)


def test_the_extra_fields_of_the_later_branch_are_read():
    (p,) = judged([row(**ALL_PROVEN)])["rows"]
    assert p["unknown"] == [] and p["why_not"] == []
    (f,) = judged([row(bill_ok=False, bill_text="12-1 not above the Treasury bill", holdings_ok=False)])["rows"]
    assert f["unknown"] == [TW.SPLIT_NOT_PROVEN, A.NO_HOLDINGS, "12-1 not above the Treasury bill"]


# ── waiting, faults, freshness ───────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_not_asked_while_the_minervini_list_is_cold():
    r = rd(reply([row()]), held=None)
    with pytest.raises(SC.StillBuilding, match="waits for the Minervini list"):
        A.read(SAT, r)
    assert r.asked == [] and A.stamp(SAT, r)[1] is None


@pytest.mark.parametrize("age,own_path", [(60, True), (2 * 3600, False)])
def test_NEGATIVE_an_old_but_current_minervini_list_is_handed_in_so_no_rebuild_starts(monkeypatch, age, own_path):
    warms, seen = [], []
    held = {"built_ts": time.time() - age, "session": "2026-12-24", "as_of": "2026-12-24"}
    monkeypatch.setattr(SB, "_scan_key", lambda: "scan")
    monkeypatch.setattr(SB, "_failures", {})
    monkeypatch.setattr(SB, "_memo", {SB._key(SAT): held})
    monkeypatch.setattr(SB, "_warm", lambda key, builder: warms.append(key))

    def build_reply(*, now, readers=None):
        seen.append(readers is None)
        assert (readers or AB.default_readers()).sst(now) == {"state": "ready", "entry": held, "reason": None}
        return reply([row()])
    monkeypatch.setattr(AB, "build_reply", build_reply)
    assert A._reply(SAT)["state"] == "ready" and (warms, seen) == ([], [own_path])


def test_NEGATIVE_not_asked_when_that_list_is_another_sessions_and_it_reads_stale():
    r = rd(reply([row()]), held={"built_ts": 5.0, "session": "2026-12-23", "as_of": "2026-12-23"})
    j = A.judge(A.read(SAT, r), SAT)
    assert r.asked == [] and j["status"] == "stale" and j["rows"] == [] and "waits for the Minervini list" in j["status_text"]


@pytest.mark.parametrize("rep,exc", [
    (reply(reason=TW.SST_NOT_READY + ": still building"), SC.StillBuilding),
    (reply(reason=TW.NO_SCAN), SC.SourceUnreadable), (reply(reason=TW.SPY_NOT_KNOWN), SC.SourceUnreadable),
    (reply(reason=TW.NOT_BUILT.format(why="KeyError")), SC.SourceUnreadable), (reply(state="error"), SC.SourceUnreadable),
    ({"state": "ready"}, SC.SourceUnreadable)])
def test_NEGATIVE_a_list_that_was_not_made_is_never_an_empty_list(rep, exc):
    with pytest.raises(exc):
        A.read(SAT, rd(rep))


def test_a_list_read_with_no_name_passing_is_current_and_empty():
    j = judged([], reason=TW.NONE_LEFT)
    assert j["status"] == "last_session" and j["rows"] == []


def test_NEGATIVE_stale_after_the_next_close_and_when_the_setups_bars_are_old():
    raw = A.read(SAT, rd(reply([row()])))
    j = A.judge(raw, MON_17)
    assert (j["status"], j["status_text"]) == ("stale", "stale: bars through 12-24, 12-28 is missing")
    old = judged([], reason=TW.NONE_LEFT, sst_as_of="2026-12-23")
    assert old["status"] == "stale" and old["trade_date"] == "2026-12-23"


def test_the_raw_keeps_only_the_ten_rows():
    raw = A.read(SAT, rd(reply([row()])))
    assert "charts" not in raw and set(raw["rows"][0]) <= set(A.KEEP)
    json.dumps(raw, allow_nan=False)
