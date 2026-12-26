"""Common Watch: the Chart Patterns adapter (contract 3.8, traps 17 and 19, 2026-12-26). Invented rows, no store."""
import copy
import json
from datetime import datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from common_watch import constants as CC
from common_watch import frames as FR
from common_watch import schema as SC
from common_watch.adapters import patterns as A
from common_watch.adapters import sst as SST
from patterns import scan as PS
from sepa import deal_status as DS

ET = ZoneInfo("America/New_York")
SAT = datetime(2026, 12, 26, 12, 0, tzinfo=ET)
MON_2AM = datetime(2026, 12, 28, 2, 0, tzinfo=ET)
MON_1559 = datetime(2026, 12, 28, 15, 59, tzinfo=ET)
MON_18 = datetime(2026, 12, 28, 18, 0, tzinfo=ET)
MON_21 = datetime(2026, 12, 28, 21, 0, tzinfo=ET)
DEALS = {"schema": DS.SCHEMA, "reviewed_at": "2026-12-24", "records": [
    {"symbol": "DEAL", "status": DS.MIXED, "role": "target", "first_public_at": "2026-11-02T13:00:00Z"}]}


def at(*a):
    return int(datetime(*a, tzinfo=ET).timestamp())


FRI_SCAN = at(2026, 12, 25, 17, 7)


def pat(sym="AAA", on="2026-12-24", since=0, **kw):
    r = {"symbol": sym, "pattern": "double_bottom", "status": "confirmed", "neckline": 20.0, "stop": 18.0, "target": 24.0,
         "pattern_low": 18.18, "last_close": 20.5, "confirmed_date": on, "bars_since_confirm": since,
         "lows": [{"date": "2026-11-10", "price": 18.2}, {"date": "2026-12-01", "price": 18.3}], "sepa": {"rs_rank": 90}}
    r.update(kw)
    return r


def forming(sym="FFF", **kw):
    r = pat(sym, **{"status": "forming", "last_close": 19.5, **kw})
    r.pop("confirmed_date"), r.pop("bars_since_confirm")
    return r


class Coll:
    """One stored doc. Any call but a find raises."""
    def __init__(self, doc=None, exc=None):
        self.doc, self.exc, self.calls = doc, exc, []

    def find_one(self, q, projection=None):
        self.calls.append((q, projection))
        if self.exc:
            raise self.exc
        return copy.deepcopy(self.doc)

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        raise AssertionError(f"store call {name}")


def rd(rows=(), gen=FRI_SCAN, coll=None, **doc):
    body = {"_id": "latest", "generated_at": gen, "symbols_scanned": 2709, "n_found": len(rows), "n_dropped": 0,
            "results": list(rows), "validation": {"double_bottom": {"n": 5}}, **doc}
    c = coll if coll is not None else Coll(body)
    idx = pd.bdate_range(end="2026-12-24", periods=200)
    bars = pd.DataFrame({k: [20.0] * 200 for k in ("open", "high", "low", "close")}, index=idx).assign(volume=1.0)
    return SimpleNamespace(coll=lambda: c, deals=lambda: DEALS, deals_mtime=lambda: 1,
                           frames=lambda syms: {s: bars for s in syms}, c=c)


@pytest.fixture(autouse=True)
def no_scan_starts(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("a scan was started")
    for name in ("start_scan", "latest", "latest_qualifiers", "_run_scan", "_run_qualifier_scan"):
        monkeypatch.setattr(PS, name, boom)


def judged(rows, now=SAT, **kw):
    return A.judge(A.read(now, rd(rows, **kw)), now)


def test_a_pattern_confirmed_at_the_last_close_is_observed_with_its_levels():
    j = judged([pat()])
    (r,) = j["rows"]
    assert (j["status"], j["trade_date"], j["status_text"]) == ("last_session", "2026-12-24",
                                                               "scan of 12-25 17:07 ET, bars through 12-24")
    assert j["coverage"]["text"] == "2,709 charts scanned, 1 patterns" and j["read_at"] == "2026-12-25T17:07:00-05:00"
    assert (r["state"], r["fold"], r["state_label"]) == ("observed", None,
                                                         "confirmed at the 12-24 close, entry not measured")
    assert (r["trigger"], r["trigger_word"], r["stop"], r["risk_pct"]) == (20.0, "neckline", 18.0, 10.0)
    assert r["exit_text"] == "Stop 18.00. Measured target 24.00."
    assert r["setup_key"] == "AAA|double_bottom|2026-11-10,2026-12-01" and r["setup_words"] == "Double bottom"
    assert r["as_of"] == "2026-12-24T13:00:00-05:00"
    assert r["chart"] == {"kind": "daily", "frame": "1D", "frame_label": "Daily", "params": {},
                          "url": "/chart-maps/common-watch/chart/patterns/AAA?setup=double_bottom"}


@pytest.mark.parametrize("row,state,fold", [
    (pat(on="2026-12-23", since=1), "missed", "stale"),
    (pat(on="2026-12-23", since=0), "missed", "stale"),                   # its bars stop a day early
    (pat(last_close=18.0), "invalidated", "failed"),
    (pat(last_close=17.0, on="2026-12-23", since=1), "invalidated", "failed"),
    (forming(), "watching", "forming"),
    (forming(last_close=17.0), "invalidated", "failed"),
    (pat(on=None), "missed", "stale"), (pat(since=None), "missed", "stale"),
    (pat("DEAL"), "watching", "deal"), (forming("DEAL"), "watching", "deal"),
])
def test_NEGATIVE_everything_else_is_folded(row, state, fold):
    j = judged([pat(), row])
    r = j["rows"][1]
    assert (r["state"], r["fold"]) == (state, fold)


def test_NEGATIVE_never_armed_never_confirmed_never_a_slot():
    j = judged([pat(), forming(), pat(on="2026-12-23", since=1)])
    assert not {r["state"] for r in j["rows"]} & {"armed", "confirmed"}
    assert CC.PATTERNS not in CC.SLOT_STATES and "A+" not in json.dumps(j)


def test_the_order_is_the_scans_own():
    assert [r["symbol"] for r in judged([pat("CCC"), pat("AAA"), pat("BBB")])["rows"]] == ["CCC", "AAA", "BBB"]


@pytest.mark.parametrize("now", [SAT, MON_2AM])
def test_a_weekend_and_a_holiday_keep_thursday(now):
    assert judged([pat()], now)["status"] == "last_session"


def test_NEGATIVE_an_old_scan_is_stale_and_shows_no_card():
    j = judged([pat(on="2026-12-23")], gen=at(2026, 12, 23, 17, 7))
    assert j["status"] == "stale" and j["status_text"] == "stale: scanned 12-23 17:07 ET, 12-24 is missing"
    assert j["trade_date"] == "2026-12-23"
    assert (j["rows"][0]["state"], j["rows"][0]["fold"], j["rows"][0]["state_label"]) == ("missed", "stale", A.OLD_SCAN)


def test_NEGATIVE_the_same_read_turns_stale_at_the_next_close_not_at_20_00(monkeypatch):
    raw = A.read(MON_1559, rd([pat()]))
    assert A.judge(raw, MON_1559)["status"] == "last_session"
    for now in (MON_18, MON_21):
        j = A.judge(raw, now)
        assert (j["status"], j["status_text"]) == ("stale", "stale: scanned 12-25 17:07 ET, 12-28 is missing")
        assert {r["fold"] for r in j["rows"]} == {"stale"}
    monkeypatch.setattr(SST, "last_session_iso", lambda now: None)                  # no calendar answer: nothing is current
    assert A.judge(raw, MON_1559)["status"] == "stale"


def test_a_scan_newer_than_the_roll_is_not_stale():
    j = judged([pat(on="2026-12-28")], MON_18, gen=at(2026, 12, 28, 17, 7))
    assert (j["status"], j["trade_date"], j["rows"][0]["state"]) == ("last_session", "2026-12-28", "observed")


def test_NEGATIVE_a_scan_stamped_past_the_pages_clock_is_stale_with_no_card():
    j = judged([pat()], datetime(2026, 12, 24, 11, 0, tzinfo=ET))
    assert j["status"] == "stale" and j["status_text"] == "stale: the scan of 12-25 17:07 ET is ahead of this clock"
    assert (j["rows"][0]["state"], j["rows"][0]["fold"]) == ("missed", "stale")


def test_NEGATIVE_a_scan_run_before_the_days_bars_landed_is_not_called_that_day():
    """Every confirmed row's last bar is 12-24, though the scan ran after Monday's close."""
    j = judged([pat(), pat("BBB", on="2026-12-22", since=2)], MON_21, gen=at(2026, 12, 28, 17, 7))
    assert (j["status"], j["trade_date"]) == ("stale", "2026-12-24")
    assert {r["fold"] for r in j["rows"]} == {"stale"}


def test_NEGATIVE_a_scan_during_the_day_never_shows_the_unfinished_bar_as_a_confirmation():
    noon = datetime(2026, 12, 28, 12, 0, tzinfo=ET)
    j = judged([pat(on="2026-12-28"), pat("BBB", on="2026-12-24", since=1)], noon, gen=at(2026, 12, 28, 11, 0))
    a, b = j["rows"]
    assert (j["trade_date"], a["state"], a["fold"], a["state_label"]) == ("2026-12-24", "watching", "forming", A.UNFINISHED)
    assert b["fold"] == "stale"


def test_a_half_day_closes_at_13():
    assert A.closed_day(datetime(2026, 12, 24, 13, 0, tzinfo=ET)).isoformat() == "2026-12-24"
    assert A.closed_day(datetime(2026, 12, 24, 12, 59, tzinfo=ET)).isoformat() == "2026-12-23"


@pytest.mark.parametrize("coll", [Coll(exc=RuntimeError("down")), "none"])
def test_NEGATIVE_a_store_fault_raises_never_an_empty_list(coll):
    r = rd(coll=coll)
    if coll == "none":
        r.coll = lambda: None
    with pytest.raises((RuntimeError, SC.SourceUnreadable)):
        A.read(SAT, r)
    with pytest.raises((RuntimeError, SC.SourceUnreadable)):
        A.stamp(SAT, r)


@pytest.mark.parametrize("coll", [Coll(None), Coll({"_id": "latest", "generated_at": 0, "results": []})])
def test_NEGATIVE_no_scan_on_file_is_no_data(coll):
    j = A.judge(A.read(SAT, rd(coll=coll)), SAT)
    assert j["status"] == "no_data" and j["status_text"] == A.NEVER_RAN and j["rows"] == []


def test_the_stamp_is_a_small_find_and_moves_with_the_scan():
    r = rd([pat()])
    s = A.stamp(SAT, r)
    assert r.c.calls == [({"_id": "latest"}, {"generated_at": 1})]
    assert s == A.stamp(SAT, rd([pat()])) and s != A.stamp(SAT, rd([pat()], gen=FRI_SCAN + 1))


def test_rows_the_scan_cut_are_said():
    assert judged([pat()], n_dropped=39)["notes"] == ["39 more patterns were cut by the scan's own row limit"]
    assert judged([pat()])["notes"] == []


def test_the_default_handle_is_opened_once(monkeypatch):
    n = []
    monkeypatch.setattr(A, "_COLL", None)
    monkeypatch.setattr(PS, "_coll", lambda: n.append(1) or None)
    assert A._coll() is None and A._coll() is None and len(n) == 2          # a dead store is asked again
    monkeypatch.setattr(PS, "_coll", lambda: n.append(1) or "h")
    assert A._coll() == "h" and A._coll() == "h" and len(n) == 3


def test_the_chart_draws_the_patterns_own_lines_and_days():
    c = A.chart("aaa", "double_bottom", SAT, rd([pat()]))
    assert (c["state"], c["symbol"], c["kind"], c["frame_label"], c["as_of"]) == ("ok", "AAA", "daily", "Daily", "2026-12-24")
    t = c["payload"]
    assert [ln["label"].split()[0] for ln in t["lines"]] == ["NECKLINE", "STOP", "TARGET"] and t["curves"] == []
    assert [(m["date"], m["label"]) for m in t["markers"]] == [("2026-11-10", "low"), ("2026-12-01", "low"),
                                                               ("2026-12-24", "confirmed")]


def test_NEGATIVE_chart_of_a_name_not_listed_a_bad_name_and_no_bars():
    assert A.chart("ZZZ", None, SAT, rd([pat()]))["reason"] == FR.NOT_LISTED
    assert A.chart("AAA", "cup_with_handle", SAT, rd([pat()]))["state"] == "empty"
    assert A.chart("A B", None, SAT, rd([pat()]))["state"] == "bad_symbol"
    r = rd([forming()])
    r.frames = lambda syms: {}
    c = A.chart("FFF", None, SAT, r)
    assert (c["state"], c["payload"], c["reason"]) == ("empty", None, FR.NO_BARS)
