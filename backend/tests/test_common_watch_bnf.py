"""Common Watch: the BNF adapter (contract 3.6, 2026-12-26). Invented rows; the tab's memo is injected."""
import json
import threading
from datetime import datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from chart_maps import bnf_dip_tab as BT
from common_watch import constants as CC
from common_watch import frames as FR
from common_watch import schema as SC
from common_watch.adapters import bnf as A
from common_watch.adapters import sst as SST
from sepa import deal_status as DS

ET = ZoneInfo("America/New_York")
SAT = datetime(2026, 12, 26, 12, 0, tzinfo=ET)
MON_1559 = datetime(2026, 12, 28, 15, 59, tzinfo=ET)
MON_1730 = datetime(2026, 12, 28, 17, 30, tzinfo=ET)
MON_2001 = datetime(2026, 12, 28, 20, 1, tzinfo=ET)
DEALS = {"schema": DS.SCHEMA, "reviewed_at": "2026-12-24", "records": [
    {"symbol": "DEAL", "status": DS.CONFIRMED_CASH, "role": "target", "first_public_at": "2026-11-02T13:00:00Z"}]}


def row(sym="AAA", section="signal", as_of="2026-12-24", **kw):
    sig = section == "signal"
    return {"symbol": sym, "name": "x", "section": section, "as_of": as_of, "close": 10.0, "sma25": 14.0,
            "dev_pct": -28.57, "vol_x": 2.4, "wick_pct": 61.0, "entry": 10.0 if sig else None, "stop": 9.0 if sig else None,
            "target": 14.0 if sig else None, "risk_pct": 10.0 if sig else None, "reward_pct": 40.0, "liquid": True,
            "missing_sessions": 0, **kw}


def entry(rows=(), session="2026-12-28", ok=2103, stale=3, other=1):
    reads = [{"symbol": f"S{i}", "state": "ok"} for i in range(ok)] + [{"symbol": "T", "state": "stale"}] * stale \
        + [{"symbol": "U", "state": "suspect"}] * other
    return {"built_ts": 1798236449.0, "session_iso": session, "reads": reads, "held": [], "rows": list(rows)}


def rd(e=None, state="ready", reason=None, stale_scan=False):
    idx = pd.bdate_range(end="2026-12-24", periods=200)
    bars = pd.DataFrame({k: [20.0] * 200 for k in ("open", "high", "low", "close")}, index=idx).assign(volume=1.0)
    return SimpleNamespace(
        cached=lambda now: {"state": state, "entry": e, "reason": reason, "stale_scan": stale_scan},
        state=lambda now: {"session": "2026-12-28", "built_ts": (e or {}).get("built_ts")}, scan_key=lambda: "k",
        held_rows=lambda now: (e or {}).get("rows"), deals=lambda: DEALS, deals_mtime=lambda: 1,
        frames=lambda syms: {s: bars for s in syms})


def judged(rows, now=SAT, **kw):
    return A.judge(A.read(now, rd(entry(rows, **kw))), now)


def test_a_signal_is_observed_and_says_the_close_is_gone():
    j = judged([row()])
    (r,) = j["rows"]
    assert (j["status"], j["status_text"], j["trade_date"]) == ("last_session", "bars through 12-24", "2026-12-24")
    assert j["coverage"] == {"n": 2103, "of": 2107, "text": "2,103 of 2,107 names read"}
    assert (r["state"], r["fold"], r["state_label"]) == ("observed", None, "signal day closed 12-24")
    assert (r["trigger"], r["trigger_word"], r["stop"], r["risk_pct"]) == (10.0, "signal close", 9.0, 10.0)
    assert r["exit_text"] == "Stop 9.00. Target the 25-day average, 14.00."
    assert r["why_not"] == [A.WHY_SIGNAL] and r["unknown"] == [] and (r["met"], r["checks"]) == (3, 3)
    assert r["chart"]["url"] == "/chart-maps/common-watch/chart/bnf/AAA" and r["as_of"] == "2026-12-24T13:00:00-05:00"


def test_NEGATIVE_a_dip_without_the_candle_is_folded_and_has_no_levels():
    (r,) = judged([row(section="watch")])["rows"]
    assert (r["state"], r["fold"], r["state_label"]) == ("watching", "forming", A.DIP_LABEL)
    assert r["trigger"] is None and r["stop"] is None and r["exit_text"] is None and r["evidence"] == []


def test_NEGATIVE_never_a_slot_never_confirmed_and_no_study_number():
    j = judged([row(), row("BBB", "watch")])
    assert CC.BNF not in CC.SLOT_STATES and not {r["state"] for r in j["rows"]} & {"armed", "confirmed"}
    s = json.dumps(j)
    assert "A+" not in s and "3.14" not in s


def test_NEGATIVE_thin_unknown_volume_and_missing_sessions_are_said():
    thin, unk, gap = judged([row(liquid=False), row(liquid=None), row(missing_sessions=2)])["rows"]
    assert any("thin" in w for w in thin["why_not"]) and unk["unknown"] == ["liquidity unknown"]
    assert "2 sessions missing in its bars" in gap["why_not"]


def test_NEGATIVE_a_pending_deal_goes_to_the_deal_fold():
    (r,) = judged([row("DEAL")])["rows"]
    assert (r["state"], r["fold"], r["state_label"], r["evidence"]) == ("watching", "deal", "cash deal pending", [])


@pytest.mark.parametrize("now", [MON_1730, MON_2001])
def test_NEGATIVE_the_same_read_is_stale_once_the_next_session_has_closed(now):
    """Its tab moves on at 20:00. From the close until then "last session" would name the session before the last."""
    raw = A.read(MON_1559, rd(entry([row()])))
    assert A.judge(raw, MON_1559)["status"] == "last_session"
    j = A.judge(raw, now)
    assert (j["status"], j["trade_date"]) == ("stale", "2026-12-24")
    assert j["status_text"] == "stale: bars through 12-24, 12-28 is missing"
    assert (j["rows"][0]["state"], j["rows"][0]["fold"]) == ("missed", "stale")


def test_the_status_word_follows_the_one_clock_of_the_swing_lists(monkeypatch):
    raw = A.read(SAT, rd(entry([row()])))
    for now in (SAT, MON_1559, MON_1730, MON_2001):
        assert (A.judge(raw, now)["status"] == "last_session") is (SST.last_session_iso(now) == "2026-12-24")
    monkeypatch.setattr(SST, "last_session_iso", lambda now: None)                  # no calendar answer: nothing is current
    j = A.judge(raw, SAT)
    assert j["status"] == "stale" and j["rows"][0]["fold"] == "stale"


def test_NEGATIVE_bars_not_landed_yet_is_stale_not_an_empty_list():
    j = judged([], MON_2001, session="2026-12-29", ok=0, stale=2107, other=0)
    assert j["status"] == "stale" and j["trade_date"] is None
    assert j["status_text"] == "stale: no name has a bar for 12-28" and j["coverage"]["n"] == 0


def test_notes_name_the_older_scan_and_the_names_without_a_bar():
    raw = A.read(SAT, rd(entry([row()]), stale_scan=True))
    assert A.judge(raw, SAT)["notes"] == [A.OLDER_SCAN, "3 names have no bar for 12-24"]
    assert judged([row()], stale=0)["notes"] == []


def test_NEGATIVE_cold_is_building_and_a_failed_build_is_unreadable():
    with pytest.raises(SC.StillBuilding):
        A.read(SAT, rd(state="warming"))
    with pytest.raises(SC.SourceUnreadable):
        A.read(SAT, rd(state="error", reason="boom"))


def test_section_words_are_the_tabs():
    assert (A.SIGNAL, A.DIP) == BT.SECTIONS


def test_the_stamp_starts_no_build_and_moves_with_the_build(monkeypatch):
    monkeypatch.setattr(BT, "_spawn", lambda *a, **k: (_ for _ in ()).throw(AssertionError("a build was started")))
    monkeypatch.setattr(BT, "_memo", {})
    monkeypatch.setattr(BT, "_cache_key", lambda: "k")
    a = A.stamp(SAT)
    assert a[:3] == ("2026-12-28", "k", None) and A.default_readers().held_rows(SAT) is None
    BT._memo[("2026-12-28", "k")] = {"built_ts": 5.0, "rows": [row()]}
    assert A.stamp(SAT)[2] == 5.0 and A.default_readers().held_rows(SAT)[0]["symbol"] == "AAA"
    assert not [t for t in threading.enumerate() if t.name.startswith("bnf-dip-tab")]


def test_the_chart_is_the_signal_days_plan_and_the_25_day_average_only():
    c = A.chart("aaa", None, SAT, rd(entry([row()])))
    t = c["payload"]
    assert (c["state"], c["symbol"], c["as_of"]) == ("ok", "AAA", "2026-12-24")
    assert [ln["label"] for ln in t["lines"]] == ["SIGNAL CLOSE 10.00", "STOP 9.00", "TARGET 14.00"]
    assert [cv["label"] for cv in t["curves"]] == ["25-day average"] and t["bands"] == []
    assert t["markers"] == [{"date": "2026-12-24", "label": "signal day", "kind": "confirm"}]


def test_NEGATIVE_the_chart_of_a_dip_has_no_plan_and_a_stranger_name_none():
    e = entry([row("BBB", "watch")])
    t = A.chart("BBB", None, SAT, rd(e))["payload"]
    assert t["lines"] == [] and t["markers"] == []
    assert A.chart("ZZZ", None, SAT, rd(e))["reason"] == FR.NOT_LISTED
    assert A.chart("ZZZ", None, SAT, rd(None))["state"] == "empty"
    assert A.chart("", None, SAT, rd(e))["state"] == "bad_symbol"


def test_NEGATIVE_recovered_dip_stays_out_of_common_watch_and_chart():
    e = entry([row("REC", "recovered")])
    assert A.read(SAT, rd(e))["rows"] == []
    assert A.chart("REC", None, SAT, rd(e))["reason"] == FR.NOT_LISTED
